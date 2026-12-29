"""
import_real.py - Imports verified real product offers and URLs from real_products.csv
into pricewise.db using parameterized SQL queries.
Run after editing real_products.csv: py import_real.py
"""

import csv
import os
import re
import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")
CSV_PATH = os.path.join(BASE_DIR, "real_products.csv")

ALLOWED_CATEGORIES = {
    "Mobiles",
    "Laptops",
    "Accessories",
    "Appliances",
    "Books",
    "Kitchen",
    "Fashion",
    "Beauty",
    "Groceries",
    "Home",
    "Sports",
}


def is_valid_http_url(url):
    """Ensure product URLs use http or https and include a valid domain."""
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def make_image_filename(product_name, explicit_filename=""):
    """Return a clean, safe image filename for static/images/products/."""
    cleaned = os.path.basename((explicit_filename or "").strip())
    if cleaned:
        return cleaned
    slug = re.sub(r"[^a-z0-9]+", "-", (product_name or "").lower()).strip("-")
    return f"{slug or 'product'}.jpg"


def _ensure_image_column(conn):
    """Add products.image_filename non-destructively if missing."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()}
    if "image_filename" not in cols:
        conn.execute(
            "ALTER TABLE products ADD COLUMN image_filename TEXT NOT NULL DEFAULT ''"
        )


def import_real_products(csv_path=CSV_PATH, db_path=DB_PATH):
    """Load real product offers from CSV into SQLite without creating duplicates."""
    conn = sqlite3.connect(db_path)
    _ensure_image_column(conn)
    stores = {
        name.strip(): sid
        for sid, name in conn.execute("SELECT store_id, store_name FROM stores")
    }
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    pids = {}
    added = 0
    updated = 0
    skipped = 0

    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for row_num, r in enumerate(csv.DictReader(f), start=2):
            name = (r.get("product_name") or "").strip()
            category = (r.get("category") or "").strip()
            brand = (r.get("brand") or "").strip()
            model = (r.get("model") or "").strip()
            description = (r.get("description") or "").strip()
            store = (r.get("store") or "").strip()
            url = (r.get("url") or "").strip()
            ptxt = (r.get("price") or "").replace(",", "").strip()
            image_filename = make_image_filename(name, r.get("image_filename") or "")

            if not name or not store or not url or not ptxt:
                skipped += 1
                continue

            if not is_valid_http_url(url):
                print(f"Row {row_num} skipped: invalid URL '{url}'")
                skipped += 1
                continue

            if category not in ALLOWED_CATEGORIES:
                print(f"Row {row_num} skipped: unsupported category '{category}'")
                skipped += 1
                continue

            try:
                price = round(float(ptxt), 2)
            except ValueError:
                print(f"Row {row_num} skipped: invalid price '{ptxt}'")
                skipped += 1
                continue

            if price <= 0:
                print(f"Row {row_num} skipped: price must be positive ({price})")
                skipped += 1
                continue

            if store not in stores:
                cur = conn.execute(
                    "INSERT INTO stores (store_name, source_type) VALUES (?, ?)",
                    (store, "retailer"),
                )
                stores[store] = cur.lastrowid

            if name not in pids:
                row = conn.execute(
                    "SELECT product_id, image_filename FROM products WHERE product_name = ?",
                    (name,),
                ).fetchone()
                if row:
                    pids[name] = row[0]
                    if not row[1]:
                        conn.execute(
                            "UPDATE products SET image_filename = ? WHERE product_id = ?",
                            (image_filename, row[0]),
                        )
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO products (
                            product_name, category, brand, model, description, image_filename
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (name, category, brand, model, description, image_filename),
                    )
                    pids[name] = cur.lastrowid

            # Match by (product_id, store_id) so URL or price updates never duplicate offers
            existing = conn.execute(
                """
                SELECT offer_id, price, product_url, data_status
                FROM offers
                WHERE product_id = ? AND store_id = ?
                """,
                (pids[name], stores[store]),
            ).fetchone()

            if existing:
                offer_id, old_price, old_url, old_status = existing
                price_changed = float(old_price) != price
                url_changed = old_url != url
                status_changed = old_status != "verified"

                if price_changed or url_changed or status_changed:
                    conn.execute(
                        """
                        UPDATE offers
                        SET price = ?, product_url = ?, fetched_at = ?, data_status = 'verified'
                        WHERE offer_id = ?
                        """,
                        (price, url, now, offer_id),
                    )
                    if price_changed:
                        conn.execute(
                            """
                            INSERT INTO price_history (offer_id, recorded_price, recorded_at)
                            VALUES (?, ?, ?)
                            """,
                            (offer_id, price, now),
                        )
                    updated += 1
                else:
                    skipped += 1
                continue

            cur = conn.execute(
                """
                INSERT INTO offers (
                    product_id, store_id, price, currency, product_url, fetched_at, data_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (pids[name], stores[store], price, "INR", url, now, "verified"),
            )
            conn.execute(
                """
                INSERT INTO price_history (offer_id, recorded_price, recorded_at)
                VALUES (?, ?, ?)
                """,
                (cur.lastrowid, price, now),
            )
            added += 1

    conn.commit()
    conn.close()
    print(f"Offers added: {added} | updated: {updated} | unchanged/skipped: {skipped}")
    return {"added": added, "updated": updated, "skipped": skipped}


if __name__ == "__main__":
    import_real_products()
