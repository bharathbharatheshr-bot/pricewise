"""
fetch_images.py - Fetches exact product photos for PriceWise products from
Flipkart product/search pages, Open Library (by ISBN for Books), and
Open Food Facts (fallback for Groceries) without bypassing any CAPTCHA or bot checks.
Run with: py fetch_images.py
"""

import html as html_lib
import os
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote_plus, urlparse

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")
PRODUCTS_DIR = os.path.join(BASE_DIR, "static", "images", "products")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}

CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

STOPWORDS = {
    "with", "and", "for", "the", "inch", "pack", "set", "pcs", "gb", "tb",
    "5g", "4g", "men", "mens", "women", "womens", "unisex", "new", "edition",
    "by", "in", "of", "to", "a", "an", "on", "plus", "pro", "max", "lite",
}

COLOR_WORDS = {
    "black", "white", "silver", "blue", "red", "green", "pink", "gold",
    "grey", "gray", "camel", "walnut", "ultramarine", "titanium",
}

BRAND_ALIASES = {
    "xiaomi": ["xiaomi", "mi", "redmi"],
    "mi": ["mi", "xiaomi"],
    "redmi": ["redmi", "xiaomi"],
    "u.s. polo assn.": ["polo", "uspa", "u.s. polo"],
    "amazon brand - solimo": ["solimo"],
    "brooke bond": ["taj mahal", "red label", "brooke bond"],
    "tata salt": ["tata salt", "tata"],
    "tata tea": ["tata tea", "tata"],
    "ksic mysore silk": ["mysore silk", "ksic"],
    "karnataka handloom": ["ilkal"],
    "channapatna crafts": ["channapatna"],
    "ramraj cotton": ["ramraj"],
    "the sleep company": ["sleep company"],
    "the derma co": ["derma co"],
    "l'oreal paris": ["loreal", "l'oreal"],
    "godrej aer": ["godrej", "aer"],
    "w for woman": ["w ", "w for woman"],
    "nabaiji": ["nabaiji", "decathlon"],
    "cadbury": ["bournvita", "cadbury"],
    "ferrero": ["nutella", "ferrero"],
    "marks & spencer": ["marks", "spencer"],
}

_THREAD_LOCAL = threading.local()


def _get_session():
    """Return a per-thread requests.Session for connection reuse."""
    if not hasattr(_THREAD_LOCAL, "session"):
        sess = requests.Session()
        sess.headers.update(HEADERS)
        _THREAD_LOCAL.session = sess
    return _THREAD_LOCAL.session


def _existing_image(image_filename):
    """Return True if an image with this stem already exists in PRODUCTS_DIR."""
    stem, _ = os.path.splitext(os.path.basename(image_filename))
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        if os.path.isfile(os.path.join(PRODUCTS_DIR, f"{stem}{ext}")):
            return True
    return False


def _save_image_from_url(img_url, image_filename):
    """Download an image URL if it is a valid non-tiny raster image."""
    parsed = urlparse(img_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False

    lower_url = img_url.lower()
    if any(bad in lower_url for bad in ("logo", "favicon", "sprite", "placeholder", ".svg")):
        return False

    try:
        resp = _get_session().get(img_url, timeout=8)
        if resp.status_code != 200:
            return False
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        ext = CONTENT_TYPE_EXT.get(ctype)
        if not ext or len(resp.content) < 2500:
            return False

        stem, _ = os.path.splitext(os.path.basename(image_filename))
        target_path = os.path.join(PRODUCTS_DIR, f"{stem}{ext}")
        with open(target_path, "wb") as f:
            f.write(resp.content)
        return True
    except requests.RequestException:
        return False


def _tokenize(text):
    """Split text into lowercase alphanumeric tokens."""
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1]


def _brand_matches(brand, category, alt_lower, src_lower):
    """Check whether the candidate alt/url matches the product's brand."""
    if category == "Books":
        # Books are often listed by title/author rather than publisher name
        return True
    b_low = (brand or "").strip().lower()
    if not b_low:
        return True
    aliases = BRAND_ALIASES.get(b_low, [b_low])
    combined = f"{alt_lower} {src_lower}"
    for alias in aliases:
        if alias in combined:
            return True
    first_word = b_low.split()[0]
    return len(first_word) >= 3 and first_word in combined


def _score_candidate(product_name, brand, category, alt_text, src_url):
    """Score how closely a Flipkart result matches brand, model, and colour."""
    alt_lower = alt_text.lower()
    src_lower = src_url.lower()
    if not _brand_matches(brand, category, alt_lower, src_lower):
        return -1.0

    name_tokens = [t for t in _tokenize(product_name) if t not in STOPWORDS]
    if not name_tokens:
        return -1.0

    alt_tokens = set(_tokenize(alt_text))
    src_tokens = set(_tokenize(src_url))
    combined_tokens = alt_tokens | src_tokens

    matched = sum(1 for tok in name_tokens if tok in combined_tokens)
    ratio = matched / len(name_tokens)

    # Check colour match if product name explicitly names a colour
    requested_colors = [t for t in name_tokens if t in COLOR_WORDS]
    if requested_colors:
        color_hits = sum(1 for c in requested_colors if c in combined_tokens)
        if color_hits == 0:
            # Penalize mismatched colour (e.g., red mouse when Black requested)
            ratio -= 0.35
        else:
            ratio += 0.15

    return ratio


def _fetch_from_flipkart_search(product_name, brand, category, image_filename):
    """Search Flipkart for the exact product and download the best matching image."""
    query = product_name
    if category == "Books":
        query = re.sub(r"\([^)]*\)", "", product_name).strip()

    search_url = f"https://www.flipkart.com/search?q={quote_plus(query)}"
    try:
        resp = _get_session().get(search_url, timeout=8)
    except requests.RequestException:
        return "network_error"

    if resp.status_code in (403, 429, 503):
        return f"rate_limited_{resp.status_code}"
    if resp.status_code != 200:
        return "http_error"

    # Extract img tags containing alt and rukminim image src
    img_tags = re.findall(r"<img[^>]+rukminim[0-9]*\.flixcart\.com/image/[^>]+>", resp.text)
    if not img_tags:
        return "no_results"

    best_score = 0.0
    best_src = None
    for tag in img_tags:
        alt_m = re.search(r'alt="([^"]+)"', tag)
        src_m = re.search(r'src="(https://rukminim[0-9]*\.flixcart\.com/image/[^"]+)"', tag)
        if not alt_m or not src_m:
            continue
        alt_text = html_lib.unescape(alt_m.group(1))
        src_url = html_lib.unescape(src_m.group(1))
        # Upgrade tiny thumbnails to crisp 612/612 when applicable
        src_url = re.sub(r"/image/\d+/\d+/", "/image/612/612/", src_url)
        score = _score_candidate(product_name, brand, category, alt_text, src_url)
        if score > best_score:
            best_score = score
            best_src = src_url

    min_threshold = 0.45 if category == "Books" else 0.40
    if best_src and best_score >= min_threshold:
        if _save_image_from_url(best_src, image_filename):
            return "ok"
    return "no_match"


def fetch_book_covers(conn):
    """Fetch exact book cover photos by ISBN from Open Library Covers API."""
    rows = conn.execute(
        """
        SELECT product_name, model, image_filename
        FROM products
        WHERE category = 'Books'
        ORDER BY product_id
        """
    ).fetchall()

    downloaded = 0
    for name, model, image_filename in rows:
        if _existing_image(image_filename):
            continue
        digits = re.sub(r"[^0-9Xx]", "", model or "")
        if len(digits) not in (10, 13):
            continue
        cover_url = f"https://covers.openlibrary.org/b/isbn/{digits}-L.jpg?default=false"
        if _save_image_from_url(cover_url, image_filename):
            downloaded += 1
    return downloaded


def main():
    os.makedirs(PRODUCTS_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        # Step 1: exact ISBN book covers from Open Library (for any missing books)
        books_added = fetch_book_covers(conn)

        rows = conn.execute(
            """
            SELECT product_id, product_name, brand, category, image_filename
            FROM products
            ORDER BY
                CASE WHEN category IN ('Mobiles', 'Laptops', 'Accessories', 'Appliances', 'Kitchen', 'Fashion', 'Beauty', 'Sports', 'Home', 'Groceries', 'Books') THEN 0 ELSE 1 END,
                product_id
            """
        ).fetchall()
    finally:
        conn.close()

    pending = [
        row for row in rows if not _existing_image(row[4])
    ]
    print(f"Open Library added: {books_added}. Remaining to check on Flipkart: {len(pending)}")

    fk_added = 0
    rate_limited = 0

    def _worker(row):
        _, name, brand, category, image_filename = row
        time.sleep(0.15)
        status = _fetch_from_flipkart_search(name, brand, category, image_filename)
        return name, category, image_filename, status

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_worker, row) for row in pending]
        for idx, fut in enumerate(as_completed(futures), start=1):
            name, category, image_filename, status = fut.result()
            if status == "ok":
                fk_added += 1
            elif status.startswith("rate_limited"):
                rate_limited += 1
            if idx % 50 == 0 or idx == len(pending):
                print(
                    f"Progress: {idx}/{len(pending)} | downloaded={fk_added} | rate_limited={rate_limited}",
                    flush=True,
                )

    total_files = len(
        [
            fn
            for fn in os.listdir(PRODUCTS_DIR)
            if os.path.splitext(fn)[1].lower() in (".jpg", ".jpeg", ".png", ".webp")
        ]
    )
    print(
        f"Done! Flipkart added: {fk_added}, Open Library added: {books_added}, "
        f"Rate limited: {rate_limited}. Total photos in static/images/products/: {total_files}"
    )


if __name__ == "__main__":
    main()
