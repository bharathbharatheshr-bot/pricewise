"""
app.py - Main Flask web application for PriceWise.
Run seed_catalog.py first if pricewise.db is missing, then start the server (py app.py).
"""

import os
import sqlite3
from datetime import datetime
from urllib.parse import quote_plus, urlparse
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, render_template, request, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman
from import_real import import_real_products

# Load environment variables from .env before configuring the app
load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-only-secret-change-in-production")

# Enforce HTTPS only in production; allow local HTTP development
IS_PRODUCTION = (
    os.getenv("FLASK_ENV", "").strip().lower() == "production"
    or os.getenv("FORCE_HTTPS", "0").strip() == "1"
)

# Content Security Policy allowing Bootstrap & Chart.js from cdn.jsdelivr.net
CSP_POLICY = {
    "default-src": "'self'",
    "script-src": ["'self'", "https://cdn.jsdelivr.net"],
    "style-src": ["'self'", "https://cdn.jsdelivr.net"],
    "img-src": ["'self'", "data:"],
    "font-src": ["'self'", "https://cdn.jsdelivr.net"],
}
Talisman(
    app,
    force_https=IS_PRODUCTION,
    content_security_policy=CSP_POLICY,
)

# Rate limiter: protect /search at 30 requests per minute per client IP
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    storage_uri="memory://",
)

# Path to the SQLite database file in the current project folder
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")
PRODUCT_IMAGES_DIR = os.path.join(BASE_DIR, "static", "images", "products")
ALLOWED_IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

# Allow-listed categories with emoji icons for the navbar and home page tiles
CATEGORIES = [
    {"name": "Mobiles", "emoji": "📱", "icon": "mobiles.svg"},
    {"name": "Laptops", "emoji": "💻", "icon": "laptops.svg"},
    {"name": "Accessories", "emoji": "🎧", "icon": "accessories.svg"},
    {"name": "Appliances", "emoji": "❄️", "icon": "appliances.svg"},
    {"name": "Books", "emoji": "📚", "icon": "books.svg"},
    {"name": "Kitchen", "emoji": "🍳", "icon": "kitchen.svg"},
    {"name": "Fashion", "emoji": "👟", "icon": "fashion.svg"},
    {"name": "Beauty", "emoji": "💄", "icon": "beauty.svg"},
    {"name": "Groceries", "emoji": "🛒", "icon": "groceries.svg"},
    {"name": "Home", "emoji": "🛋️", "icon": "home.svg"},
    {"name": "Sports", "emoji": "⚽", "icon": "sports.svg"},
]
ALLOWED_CATEGORIES = {item["name"] for item in CATEGORIES}
CATEGORY_EMOJI_MAP = {item["name"]: item["emoji"] for item in CATEGORIES}
CATEGORY_ICON_MAP = {item["name"]: item["icon"] for item in CATEGORIES}

MAX_SEARCH_LENGTH = 60
PER_PAGE = 12


def _parse_page_arg():
    """Safely parse ?page= query argument into a positive integer."""
    raw_page = request.args.get("page", "1").strip()
    try:
        return max(1, int(raw_page))
    except ValueError:
        return 1


def _build_pagination(total_count, requested_page, per_page=PER_PAGE):
    """Compute pagination metadata and compact page number window."""
    total_pages = max(1, (total_count + per_page - 1) // per_page)
    page = min(max(1, requested_page), total_pages)
    offset = (page - 1) * per_page

    if total_pages <= 7:
        page_numbers = list(range(1, total_pages + 1))
    else:
        page_numbers = [1]
        window_start = max(2, page - 1)
        window_end = min(total_pages - 1, page + 1)
        if window_start > 2:
            page_numbers.append(None)
        page_numbers.extend(range(window_start, window_end + 1))
        if window_end < total_pages - 1:
            page_numbers.append(None)
        page_numbers.append(total_pages)

    start_item = offset + 1 if total_count > 0 else 0
    end_item = min(offset + per_page, total_count)

    return {
        "page": page,
        "per_page": per_page,
        "offset": offset,
        "total_count": total_count,
        "total_pages": total_pages,
        "has_prev": page > 1,
        "has_next": page < total_pages,
        "prev_page": page - 1,
        "next_page": page + 1,
        "page_numbers": page_numbers,
        "start_item": start_item,
        "end_item": end_item,
    }


def get_db_connection():
    """Open a read/write SQLite connection with dictionary-like row access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def format_inr(value):
    """Format a numeric price with commas for readable Indian Rupee display."""
    if value is None:
        return "0"
    number = int(round(float(value)))
    s = str(number)
    if len(s) <= 3:
        return s
    # Last 3 digits, then groups of 2 digits (e.g., 1,24,999)
    last_three = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return ",".join(groups) + "," + last_three


def escape_like(text):
    """Escape SQL LIKE wildcard characters (% and _) in user search input."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

SYNONYMS = {
    "perfume": ["fragrance", "parfum", "eau de"],
    "phone": ["smartphone", "mobile"],
    "sofa": ["couch"],
    "tv": ["television"],
    "shoes": ["shoe", "footwear"],
    "cooker": ["pressure cooker"],
}


def search_terms(keyword):
    """Split the keyword into words; each word gets singular and synonym forms."""
    groups = []
    for word in keyword.lower().split():
        forms = {word}
        if word.endswith("ies") and len(word) > 4:
            forms.add(word[:-3] + "y")
        if word.endswith("es") and len(word) > 3:
            forms.add(word[:-2])
        if word.endswith("s") and len(word) > 3:
            forms.add(word[:-1])
        for form in list(forms):
            forms.update(SYNONYMS.get(form, []))
        groups.append(forms)
    return groups


def safe_external_url(url):
    """Allow only http/https URLs for external store links."""
    if not url:
        return ""
    parsed = urlparse(url.strip())
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return url.strip()
    return ""


def _resolve_product_image(image_filename, category):
    """Return (image_url, fallback_url, has_product_image) for a product."""
    cat_icon = CATEGORY_ICON_MAP.get(category)
    fallback_url = (
        url_for("static", filename=f"images/categories/{cat_icon}")
        if cat_icon
        else ""
    )

    safe_name = os.path.basename((image_filename or "").strip())
    if safe_name and os.path.isdir(PRODUCT_IMAGES_DIR):
        candidates = [safe_name]
        stem, _ = os.path.splitext(safe_name)
        for ext in ALLOWED_IMAGE_EXTENSIONS:
            candidate = f"{stem}{ext}"
            if candidate not in candidates:
                candidates.append(candidate)

        for candidate in candidates:
            full_path = os.path.join(PRODUCT_IMAGES_DIR, candidate)
            if os.path.isfile(full_path):
                return (
                    url_for("static", filename=f"images/products/{candidate}"),
                    fallback_url,
                    True,
                )

    return fallback_url, fallback_url, False


def _offer_status_meta(data_status):
    """Map database data_status to UI badge text and boolean flags."""
    normalized = str(data_status or "").strip().lower()
    if normalized == "verified":
        return "Verified", True, False
    if normalized == "live":
        return "Live", False, True
    return "Sample price", False, False


CHART_COLORS = [
    "#1463ff",  # PriceWise Blue
    "#10b981",  # Emerald Green
    "#f59e0b",  # Amber
    "#7c3aed",  # Violet
    "#ef4444",  # Coral Red
    "#0891b2",  # Cyan
]


def _parse_recorded_at(raw_timestamp):
    """Parse stored UTC timestamp strings into a datetime when possible."""
    text = (raw_timestamp or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def build_price_history_chart(history_rows):
    """Format price_history rows into per-store Chart.js datasets."""
    if len(history_rows) < 2:
        return {"has_history": False, "labels": [], "datasets": []}

    parsed_entries = []
    distinct_dates = set()
    distinct_timestamps = set()

    for row in history_rows:
        raw_ts = str(row["recorded_at"]).strip()
        dt = _parse_recorded_at(raw_ts)
        date_key = dt.strftime("%Y-%m-%d") if dt else raw_ts[:10]
        distinct_dates.add(date_key)
        distinct_timestamps.add(raw_ts)
        parsed_entries.append((row["store_name"], float(row["recorded_price"]), raw_ts, dt, date_key))

    # Require at least 2 distinct points in time to draw a meaningful trend line
    if len(distinct_timestamps) < 2:
        return {"has_history": False, "labels": [], "datasets": []}

    use_time_labels = len(distinct_dates) < 2
    labels = []
    label_index = {}
    store_series = {}

    for store_name, price, raw_ts, dt, date_key in parsed_entries:
        if use_time_labels:
            bucket_key = raw_ts
            display_label = dt.strftime("%d %b, %H:%M") if dt else raw_ts
        else:
            bucket_key = date_key
            display_label = dt.strftime("%d %b %Y") if dt else date_key

        if bucket_key not in label_index:
            label_index[bucket_key] = len(labels)
            labels.append(display_label)

        if store_name not in store_series:
            store_series[store_name] = {}
        store_series[store_name][bucket_key] = round(price, 2)

    if len(labels) < 2:
        return {"has_history": False, "labels": [], "datasets": []}

    ordered_keys = list(label_index.keys())
    datasets = []
    for idx, (store_name, price_by_key) in enumerate(store_series.items()):
        color = CHART_COLORS[idx % len(CHART_COLORS)]
        datasets.append(
            {
                "label": store_name,
                "data": [price_by_key.get(key) for key in ordered_keys],
                "borderColor": color,
                "backgroundColor": color,
                "borderWidth": 2.5,
                "pointRadius": 4,
                "pointHoverRadius": 6,
                "tension": 0.25,
                "fill": False,
                "spanGaps": True,
            }
        )

    return {
        "has_history": True,
        "labels": labels,
        "datasets": datasets,
    }


@app.context_processor
def inject_globals():
    """Make categories and helper values available to all Jinja templates."""
    return {
        "categories": CATEGORIES,
        "category_emojis": CATEGORY_EMOJI_MAP,
        "category_icons": CATEGORY_ICON_MAP,
        "max_search_length": MAX_SEARCH_LENGTH,
    }


def _fetch_top_deals(requested_page=1):
    """Load paginated demo and live products with lowest offer price and store count."""
    deals = []
    db_error = None
    pagination = _build_pagination(0, requested_page)

    if not os.path.exists(DB_PATH):
        db_error = "Database not found. Run 'py seed_catalog.py' first to load products."
        return deals, pagination, db_error

    conn = get_db_connection()
    try:
        total_count = conn.execute(
            """
            SELECT COUNT(DISTINCT p.product_id)
            FROM products p
            INNER JOIN offers o ON p.product_id = o.product_id
            """
        ).fetchone()[0]

        pagination = _build_pagination(total_count, requested_page)

        rows = conn.execute(
            """
            SELECT
                p.product_id,
                p.product_name,
                p.category,
                p.brand,
                p.model,
                p.image_filename,
                MIN(o.price) AS min_price,
                COUNT(DISTINCT o.store_id) AS store_count,
                CASE
                    WHEN SUM(CASE WHEN o.data_status = 'verified' THEN 1 ELSE 0 END) > 0
                    THEN 'Verified'
                    WHEN SUM(CASE WHEN o.data_status = 'live' THEN 1 ELSE 0 END) > 0
                    THEN 'Live'
                    ELSE 'Sample price'
                END AS status_badge
            FROM products p
            INNER JOIN offers o ON p.product_id = o.product_id
            GROUP BY p.product_id
            ORDER BY
                CASE WHEN SUM(CASE WHEN o.data_status = 'verified' THEN 1 ELSE 0 END) > 0 THEN 0 ELSE 1 END,
                p.product_name ASC
            LIMIT ? OFFSET ?
            """,
            (pagination["per_page"], pagination["offset"]),
        ).fetchall()

        for row in rows:
            image_url, fallback_url, has_product_image = _resolve_product_image(
                row["image_filename"], row["category"]
            )
            deals.append(
                {
                    "product_id": row["product_id"],
                    "product_name": row["product_name"],
                    "category": row["category"],
                    "brand": row["brand"],
                    "model": row["model"],
                    "image_filename": row["image_filename"],
                    "image_url": image_url,
                    "fallback_image_url": fallback_url,
                    "has_product_image": has_product_image,
                    "min_price_formatted": format_inr(row["min_price"]),
                    "store_count": row["store_count"],
                    "status_badge": row["status_badge"],
                }
            )
    except sqlite3.OperationalError:
        db_error = "Database tables are missing. Run 'py seed.py' to initialize them."
    finally:
        conn.close()

    return deals, pagination, db_error


def _fetch_hero_snapshot():
    """Load one verified product with multiple real store offers for the hero card."""
    if not os.path.exists(DB_PATH):
        return None
    conn = get_db_connection()
    try:
        prod = conn.execute(
            """
            SELECT p.product_id, p.product_name
            FROM products p
            INNER JOIN offers o ON p.product_id = o.product_id
            WHERE o.data_status = 'verified'
            GROUP BY p.product_id
            HAVING COUNT(DISTINCT o.store_id) >= 2
            ORDER BY COUNT(DISTINCT o.store_id) DESC, p.product_id ASC
            LIMIT 1
            """
        ).fetchone()
        if prod is None:
            return None

        offer_rows = conn.execute(
            """
            SELECT s.store_name, o.price
            FROM offers o
            INNER JOIN stores s ON o.store_id = s.store_id
            WHERE o.product_id = ? AND o.data_status = 'verified'
            ORDER BY o.price ASC
            LIMIT 3
            """,
            (prod["product_id"],),
        ).fetchall()
        if not offer_rows:
            return None

        return {
            "product_id": prod["product_id"],
            "product_name": prod["product_name"],
            "offers": [
                {
                    "store_name": row["store_name"],
                    "price_formatted": format_inr(row["price"]),
                    "is_lowest": idx == 0,
                }
                for idx, row in enumerate(offer_rows)
            ],
        }
    except sqlite3.OperationalError:
        return None
    finally:
        conn.close()


def _fetch_category_counts():
    """Return product counts per category for category tile subtitles."""
    if not os.path.exists(DB_PATH):
        return {}
    conn = get_db_connection()
    try:
        rows = conn.execute(
            "SELECT category, COUNT(*) AS total FROM products GROUP BY category"
        ).fetchall()
        return {row["category"]: row["total"] for row in rows}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


@app.route("/")
def home():
    """Render the PriceWise front page with hero, categories, and paginated deals."""
    requested_page = _parse_page_arg()
    deals, pagination, db_error = _fetch_top_deals(requested_page)
    hero_snapshot = _fetch_hero_snapshot()
    category_counts = _fetch_category_counts()

    return render_template(
        "home.html",
        deals=deals,
        pagination=pagination,
        hero_snapshot=hero_snapshot,
        category_counts=category_counts,
        db_error=db_error,
        refresh_result=None,
        search_query="",
        selected_category="",
    )


@app.route("/refresh", methods=["GET", "POST"])
def refresh_live_data():
    """Sync verified products from real_products.csv without adding fake/DummyJSON items."""
    sync_counts = import_real_products()
    refresh_result = {
        "ok": True,
        "added": sync_counts["added"],
        "updated": sync_counts["updated"],
        "skipped": sync_counts["skipped"],
    }
    requested_page = _parse_page_arg()
    deals, pagination, db_error = _fetch_top_deals(requested_page)
    hero_snapshot = _fetch_hero_snapshot()
    category_counts = _fetch_category_counts()
    return render_template(
        "home.html",
        deals=deals,
        pagination=pagination,
        hero_snapshot=hero_snapshot,
        category_counts=category_counts,
        db_error=db_error,
        refresh_result=refresh_result,
        search_query="",
        selected_category="",
    )


def _clean_search_keyword(raw_text):
    """Trim whitespace and enforce MAX_SEARCH_LENGTH on user search input."""
    cleaned = (raw_text or "").strip()
    was_truncated = False
    if len(cleaned) > MAX_SEARCH_LENGTH:
        cleaned = cleaned[:MAX_SEARCH_LENGTH]
        was_truncated = True
    return cleaned, was_truncated


def _build_external_search_links(keyword):
    """Build URL-encoded fallback search URLs for Amazon, Flipkart, and Croma."""
    encoded = quote_plus(keyword)
    return [
        {"store_name": "Amazon", "url": f"https://www.amazon.in/s?k={encoded}"},
        {"store_name": "Flipkart", "url": f"https://www.flipkart.com/search?q={encoded}"},
        {"store_name": "Croma", "url": f"https://www.croma.com/searchB?q={encoded}"},
    ]


def _run_search_query(where_sql, params, requested_page):
    """Query paginated matching products and their sorted store offers."""
    conn = get_db_connection()
    try:
        total_count = conn.execute(
            f"""
            SELECT COUNT(DISTINCT p.product_id)
            FROM products p
            INNER JOIN offers o ON p.product_id = o.product_id
            {where_sql}
            """,
            params,
        ).fetchone()[0]

        pagination = _build_pagination(total_count, requested_page)

        product_rows = conn.execute(
            f"""
            SELECT
                p.product_id,
                p.product_name,
                p.category,
                p.brand,
                p.model,
                p.description,
                p.image_filename,
                MIN(o.price) AS min_price,
                COUNT(DISTINCT o.store_id) AS store_count,
                CASE
                    WHEN SUM(CASE WHEN o.data_status = 'verified' THEN 1 ELSE 0 END) > 0
                    THEN 'Verified'
                    WHEN SUM(CASE WHEN o.data_status = 'live' THEN 1 ELSE 0 END) > 0
                    THEN 'Live'
                    ELSE 'Sample price'
                END AS status_badge
            FROM products p
            INNER JOIN offers o ON p.product_id = o.product_id
            {where_sql}
            GROUP BY p.product_id
            ORDER BY
                CASE WHEN SUM(CASE WHEN o.data_status = 'verified' THEN 1 ELSE 0 END) > 0 THEN 0 ELSE 1 END,
                min_price ASC,
                p.product_name ASC
            LIMIT ? OFFSET ?
            """,
            params + [pagination["per_page"], pagination["offset"]],
        ).fetchall()

        results = []
        for row in product_rows:
            offer_rows = conn.execute(
                """
                SELECT
                    s.store_name,
                    o.price,
                    o.currency,
                    o.product_url,
                    o.data_status
                FROM offers o
                INNER JOIN stores s ON o.store_id = s.store_id
                WHERE o.product_id = ?
                ORDER BY o.price ASC
                """,
                (row["product_id"],),
            ).fetchall()

            offers_list = []
            for offer in offer_rows:
                status_label, _, _ = _offer_status_meta(offer["data_status"])
                offers_list.append(
                    {
                        "store_name": offer["store_name"],
                        "price_formatted": format_inr(offer["price"]),
                        "product_url": safe_external_url(offer["product_url"]),
                        "status_label": status_label,
                    }
                )

            image_url, fallback_url, has_product_image = _resolve_product_image(
                row["image_filename"], row["category"]
            )
            results.append(
                {
                    "product_id": row["product_id"],
                    "product_name": row["product_name"],
                    "category": row["category"],
                    "brand": row["brand"],
                    "model": row["model"],
                    "description": row["description"],
                    "image_filename": row["image_filename"],
                    "image_url": image_url,
                    "fallback_image_url": fallback_url,
                    "has_product_image": has_product_image,
                    "min_price_formatted": format_inr(row["min_price"]),
                    "store_count": row["store_count"],
                    "status_badge": row["status_badge"],
                    "offers": offers_list,
                }
            )
        return results, pagination
    finally:
        conn.close()


@app.route("/suggest")
@limiter.limit("30 per minute")
def suggest():
    """Return up to 5 matching product names from the database for autocomplete."""
    keyword, _ = _clean_search_keyword(request.args.get("q", ""))
    if not keyword or not os.path.exists(DB_PATH):
        return jsonify({"suggestions": []})

    contains_like = f"%{escape_like(keyword)}%"
    prefix_like = f"{escape_like(keyword)}%"

    conn = get_db_connection()
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT product_name
            FROM products
            WHERE product_name LIKE ? ESCAPE '\\'
               OR brand LIKE ? ESCAPE '\\'
               OR model LIKE ? ESCAPE '\\'
            ORDER BY
                CASE WHEN LOWER(product_name) LIKE LOWER(?) ESCAPE '\\' THEN 0 ELSE 1 END,
                product_name ASC
            LIMIT 5
            """,
            (contains_like, contains_like, contains_like, prefix_like),
        ).fetchall()
        suggestions = [row["product_name"] for row in rows]
    except sqlite3.OperationalError:
        suggestions = []
    finally:
        conn.close()

    return jsonify({"suggestions": suggestions})


@app.route("/search")
@limiter.limit("30 per minute")
def search():
    """Search demo and live products, falling back to DummyJSON if < 3 local matches."""
    search_query, was_truncated = _clean_search_keyword(request.args.get("q", ""))

    # Validate category against the fixed allow-list
    raw_category = request.args.get("category", "").strip()
    selected_category = ""
    invalid_category = False
    if raw_category:
        if raw_category in ALLOWED_CATEGORIES:
            selected_category = raw_category
        else:
            invalid_category = True
                

    requested_page = _parse_page_arg()
    results = []
    pagination = _build_pagination(0, requested_page)
    db_error = None
    live_notice = None
    external_search_links = []

    if not os.path.exists(DB_PATH):
        db_error = "Database not found. Run 'py seed_catalog.py' first to load products."
    elif not invalid_category:
        try:
            conditions = []
            params = []

            if search_query:
                for forms in search_terms(search_query):
                    group = []
                    for form in forms:
                        like_term = f"%{escape_like(form)}%"
                        group.append(
                            "(p.product_name LIKE ? ESCAPE '\\' "
                            "OR p.brand LIKE ? ESCAPE '\\' "
                            "OR p.model LIKE ? ESCAPE '\\' "
                            "OR p.category LIKE ? ESCAPE '\\' "
                            "OR p.description LIKE ? ESCAPE '\\')"
                        )
                        params.extend([like_term] * 5)
                    conditions.append("(" + " OR ".join(group) + ")")

            if selected_category:
                conditions.append("p.category = ?")
                params.append(selected_category)

            where_sql = "WHERE " + " AND ".join(conditions) if conditions else ""

            results, pagination = _run_search_query(where_sql, params, requested_page)

            fallback_term = search_query or selected_category
            if not results and fallback_term:
                external_search_links = _build_external_search_links(fallback_term)
        except sqlite3.OperationalError:
            db_error = "Database tables are missing. Run 'py seed_catalog.py' to initialize them."

    return render_template(
        "search.html",
        results=results,
        pagination=pagination,
        search_query=search_query,
        selected_category=selected_category,
        invalid_category=invalid_category,
        was_truncated=was_truncated,
        live_notice=live_notice,
        external_search_links=external_search_links,
        db_error=db_error,
    )


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    """Render the product detail page with price comparison and price history chart."""
    product = None
    offers = []
    price_history_data = {"has_history": False, "labels": [], "datasets": []}
    db_error = None

    if not os.path.exists(DB_PATH):
        db_error = "Database not found. Run 'py seed_catalog.py' first to load products."
    else:
        conn = get_db_connection()
        try:
            product_row = conn.execute(
                """
                SELECT
                    product_id,
                    product_name,
                    category,
                    brand,
                    model,
                    description,
                    image_filename
                FROM products
                WHERE product_id = ?
                """,
                (product_id,),
            ).fetchone()

            if product_row is None:
                abort(404)

            offer_rows = conn.execute(
                """
                SELECT
                    o.offer_id,
                    s.store_name,
                    o.price,
                    o.currency,
                    o.product_url,
                    o.fetched_at,
                    o.data_status
                FROM offers o
                INNER JOIN stores s ON o.store_id = s.store_id
                WHERE o.product_id = ?
                ORDER BY o.price ASC, s.store_name ASC
                """,
                (product_id,),
            ).fetchall()

            history_rows = conn.execute(
                """
                SELECT
                    s.store_name,
                    ph.recorded_price,
                    ph.recorded_at
                FROM price_history ph
                INNER JOIN offers o ON ph.offer_id = o.offer_id
                INNER JOIN stores s ON o.store_id = s.store_id
                WHERE o.product_id = ?
                ORDER BY ph.recorded_at ASC, s.store_name ASC
                """,
                (product_id,),
            ).fetchall()

            price_history_data = build_price_history_chart(history_rows)

            min_price = offer_rows[0]["price"] if offer_rows else None

            for offer in offer_rows:
                status_label, is_verified, is_live = _offer_status_meta(offer["data_status"])
                offers.append(
                    {
                        "offer_id": offer["offer_id"],
                        "store_name": offer["store_name"],
                        "price": offer["price"],
                        "price_formatted": format_inr(offer["price"]),
                        "fetched_at": offer["fetched_at"],
                        "status_label": status_label,
                        "is_verified": is_verified,
                        "is_live": is_live,
                        "product_url": safe_external_url(offer["product_url"]),
                        "is_lowest": min_price is not None and offer["price"] == min_price,
                    }
                )

            image_url, fallback_url, has_product_image = _resolve_product_image(
                product_row["image_filename"], product_row["category"]
            )
            product = {
                "product_id": product_row["product_id"],
                "product_name": product_row["product_name"],
                "category": product_row["category"],
                "brand": product_row["brand"],
                "model": product_row["model"],
                "description": product_row["description"],
                "image_filename": product_row["image_filename"],
                "image_url": image_url,
                "fallback_image_url": fallback_url,
                "has_product_image": has_product_image,
                "min_price_formatted": format_inr(min_price) if min_price is not None else None,
                "store_count": len(offers),
            }
        except sqlite3.OperationalError:
            db_error = "Database tables are missing. Run 'py seed_catalog.py' to initialize them."
        finally:
            conn.close()

    return render_template(
        "product.html",
        product=product,
        offers=offers,
        price_history_data=price_history_data,
        db_error=db_error,
        search_query="",
        selected_category=product["category"] if product else "",
    )


@app.errorhandler(404)
def page_not_found(_error):
    """Render a friendly 404 page when a product ID or route does not exist."""
    return (
        render_template(
            "404.html",
            search_query="",
            selected_category="",
        ),
        404,
    )


@app.errorhandler(500)
def internal_server_error(_error):
    """Render a friendly 500 page on unexpected server errors."""
    return (
        render_template(
            "500.html",
            search_query="",
            selected_category="",
        ),
        500,
    )


if __name__ == "__main__":
    # Debug stays disabled unless FLASK_DEBUG=1 is explicitly set
    debug_mode = os.getenv("FLASK_DEBUG", "0").strip() == "1"
    app.run(host="127.0.0.1", port=5000, debug=debug_mode)
