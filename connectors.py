"""
connectors.py - Fetches live product catalog items from DummyJSON API into pricewise.db.
Run manually with: py connectors.py
"""

import os
import sqlite3
from datetime import datetime, timezone
from urllib.parse import quote_plus, urlparse

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")

DUMMYJSON_URL = "https://dummyjson.com/products?limit=0"
DUMMYJSON_SEARCH_URL = "https://dummyjson.com/products/search"
USD_TO_INR_RATE = 83
LIVE_STORE_NAME = "DummyJSON Live"

# Map DummyJSON categories to PriceWise's 11 allow-listed categories
CATEGORY_MAP = {
    "smartphones": "Mobiles",
    "mobiles": "Mobiles",
    "tablets": "Mobiles",
    "laptops": "Laptops",
    "mobile-accessories": "Accessories",
    "electronics": "Accessories",
    "appliances": "Appliances",
    "books": "Books",
    "kitchen-accessories": "Kitchen",
    "kitchen": "Kitchen",
    "mens-shirts": "Fashion",
    "mens-shoes": "Fashion",
    "mens-watches": "Fashion",
    "womens-dresses": "Fashion",
    "womens-shoes": "Fashion",
    "womens-watches": "Fashion",
    "womens-bags": "Fashion",
    "womens-jewellery": "Fashion",
    "sunglasses": "Fashion",
    "tops": "Fashion",
    "fashion": "Fashion",
    "beauty": "Beauty",
    "fragrances": "Beauty",
    "skin-care": "Beauty",
    "groceries": "Groceries",
    "furniture": "Home",
    "home-decoration": "Home",
    "home": "Home",
    "lighting": "Home",
    "sports-accessories": "Sports",
    "sports": "Sports",
}


def _safe_http_url(url):
    """Allow only valid http/https URLs."""
    if not url:
        return ""
    parsed = urlparse(str(url).strip())
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return str(url).strip()
    return ""


def _ensure_tables(cursor):
    """Create tables if missing and ensure optional thumbnail column exists."""
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            brand TEXT NOT NULL,
            model TEXT NOT NULL,
            description TEXT NOT NULL
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS stores (
            store_id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_name TEXT NOT NULL,
            source_type TEXT NOT NULL
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS offers (
            offer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            store_id INTEGER NOT NULL,
            price REAL NOT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            product_url TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            data_status TEXT NOT NULL DEFAULT 'demo',
            FOREIGN KEY (product_id) REFERENCES products(product_id),
            FOREIGN KEY (store_id) REFERENCES stores(store_id)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS price_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id INTEGER NOT NULL,
            recorded_price REAL NOT NULL,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY (offer_id) REFERENCES offers(offer_id)
        )
        """
    )

    # Add thumbnail column non-destructively if an older DB does not have it yet
    columns = {row[1] for row in cursor.execute("PRAGMA table_info(products)").fetchall()}
    if "thumbnail" not in columns:
        cursor.execute("ALTER TABLE products ADD COLUMN thumbnail TEXT NOT NULL DEFAULT ''")


def _extract_product(raw_item):
    """Keep only title, brand, category, INR price, and thumbnail from an API item."""
    if not isinstance(raw_item, dict):
        return None

    raw_category = str(raw_item.get("category") or "").strip().lower()
    mapped_category = CATEGORY_MAP.get(raw_category)
    if not mapped_category:
        return None

    title = str(raw_item.get("title") or "").strip()
    if not title:
        return None

    brand = str(raw_item.get("brand") or "Generic").strip() or "Generic"

    try:
        usd_price = float(raw_item.get("price"))
    except (TypeError, ValueError):
        return None
    if usd_price <= 0:
        return None

    price_inr = round(usd_price * USD_TO_INR_RATE, 2)
    thumbnail = _safe_http_url(raw_item.get("thumbnail"))

    return {
        "title": title,
        "brand": brand,
        "category": mapped_category,
        "price": price_inr,
        "thumbnail": thumbnail,
    }


def _get_or_create_live_store(cursor):
    """Return the store_id for the live DummyJSON store, inserting it if needed."""
    row = cursor.execute(
        "SELECT store_id FROM stores WHERE store_name = ?",
        (LIVE_STORE_NAME,),
    ).fetchone()
    if row:
        return row[0]

    cursor.execute(
        "INSERT INTO stores (store_name, source_type) VALUES (?, ?)",
        (LIVE_STORE_NAME, "live"),
    )
    return cursor.lastrowid


def _save_live_items(cleaned_items, target_db):
    """Persist cleaned live products/offers with parameterized SQL, skipping duplicates."""
    if not cleaned_items:
        return {"ok": True, "added": 0, "skipped": 0, "error": None}

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    added = 0
    skipped = 0

    conn = sqlite3.connect(target_db)
    try:
        cursor = conn.cursor()
        _ensure_tables(cursor)
        store_id = _get_or_create_live_store(cursor)

        for item in cleaned_items:
            # Skip duplicate products already stored with the same name and brand
            existing_product = cursor.execute(
                """
                SELECT product_id
                FROM products
                WHERE LOWER(product_name) = LOWER(?) AND LOWER(brand) = LOWER(?)
                """,
                (item["title"], item["brand"]),
            ).fetchone()

            if existing_product is not None:
                product_id = existing_product[0]
                existing_offer = cursor.execute(
                    """
                    SELECT offer_id
                    FROM offers
                    WHERE product_id = ? AND store_id = ?
                    """,
                    (product_id, store_id),
                ).fetchone()
                if existing_offer is not None:
                    skipped += 1
                    continue
            else:
                model_label = "Live"
                description = f"Live catalog item from {item['brand']} in {item['category']}."
                cursor.execute(
                    """
                    INSERT INTO products (product_name, category, brand, model, description, thumbnail)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["title"],
                        item["category"],
                        item["brand"],
                        model_label,
                        description,
                        item["thumbnail"],
                    ),
                )
                product_id = cursor.lastrowid

            product_url = f"https://dummyjson.com/products/search?q={quote_plus(item['title'])}"
            cursor.execute(
                """
                INSERT INTO offers (
                    product_id, store_id, price, currency, product_url, fetched_at, data_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (product_id, store_id, item["price"], "INR", product_url, now_iso, "live"),
            )
            offer_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO price_history (offer_id, recorded_price, recorded_at)
                VALUES (?, ?, ?)
                """,
                (offer_id, item["price"], now_iso),
            )
            added += 1

        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        return {
            "ok": False,
            "added": 0,
            "skipped": 0,
            "error": f"Database error while saving live products: {exc}",
        }
    finally:
        conn.close()

    return {
        "ok": True,
        "added": added,
        "skipped": skipped,
        "error": None,
    }


def _fetch_and_extract(url, params=None):
    """Fetch DummyJSON products and extract allowed fields."""
    response = requests.get(url, params=params, timeout=10)
    response.raise_for_status()
    payload = response.json()
    raw_products = payload.get("products", [])
    cleaned = []
    for raw_item in raw_products:
        item = _extract_product(raw_item)
        if item is not None:
            cleaned.append(item)
    return cleaned


def fetch_and_store_live_products(db_path=None):
    """Fetch DummyJSON catalog products and store non-duplicate live offers."""
    target_db = db_path or DB_PATH

    try:
        cleaned_items = _fetch_and_extract(DUMMYJSON_URL)
    except (requests.RequestException, ValueError) as exc:
        # Keep the site running cleanly when the external API is unreachable or invalid
        return {
            "ok": False,
            "added": 0,
            "skipped": 0,
            "error": f"Could not fetch live products: {exc}",
        }

    return _save_live_items(cleaned_items, target_db)


def search_and_store_live_products(keyword, db_path=None):
    """Search DummyJSON by keyword and store non-duplicate live matches in SQLite."""
    clean_keyword = str(keyword or "").strip()[:60]
    if not clean_keyword:
        return {"ok": True, "added": 0, "skipped": 0, "error": None}

    target_db = db_path or DB_PATH

    try:
        cleaned_items = _fetch_and_extract(DUMMYJSON_SEARCH_URL, params={"q": clean_keyword})
    except (requests.RequestException, ValueError) as exc:
        # Keep search functional using local results even if the external API fails
        return {
            "ok": False,
            "added": 0,
            "skipped": 0,
            "error": f"Live search unavailable: {exc}",
        }

    return _save_live_items(cleaned_items, target_db)


if __name__ == "__main__":
    result = fetch_and_store_live_products()
    if result["ok"]:
        print(f"Imported {result['added']}, skipped {result['skipped']}")
    else:
        print(f"Live sync failed safely: {result['error']}")
