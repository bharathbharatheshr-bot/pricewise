"""
verify_links.py - Checks every verified product URL in pricewise.db before your demo
to spot broken (404) or invalid links.
Run on your Windows terminal (with internet) using: py verify_links.py
"""

import os
import sqlite3
from urllib.parse import urlparse

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-IN,en;q=0.9",
}


def check_links(db_path=DB_PATH):
    """Test each verified offer URL and report status codes."""
    if not os.path.exists(db_path):
        print("Database not found:", db_path)
        return

    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        """
        SELECT o.offer_id, p.product_name, s.store_name, o.price, o.product_url
        FROM offers o
        JOIN products p ON o.product_id = p.product_id
        JOIN stores s ON o.store_id = s.store_id
        WHERE LOWER(o.data_status) = 'verified'
        ORDER BY p.product_name, s.store_name
        """
    ).fetchall()
    conn.close()

    if not rows:
        print("No verified offers found in pricewise.db.")
        return

    print(f"Checking {len(rows)} verified product URL(s)...\n")
    broken = 0

    for offer_id, product_name, store_name, price, url in rows:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            print(f"[INVALID] #{offer_id} {product_name} ({store_name}) -> {url}")
            broken += 1
            continue

        try:
            resp = requests.get(url, headers=HEADERS, timeout=12, allow_redirects=True)
            code = resp.status_code
            if code == 404 or code >= 500:
                print(f"[BROKEN {code}] #{offer_id} {product_name} | {store_name} | {url}")
                broken += 1
            elif code in (403, 429, 503):
                # Some stores block automated scripts with 403/503 even when valid in browser
                print(f"[BOT-CHECK {code}] #{offer_id} {product_name} | {store_name} (test manually in browser)")
            else:
                print(f"[OK {code}] #{offer_id} {product_name} | {store_name} | Rs.{int(price)}")
        except requests.RequestException as exc:
            print(f"[ERROR] #{offer_id} {product_name} | {store_name} -> {exc}")
            broken += 1

    print(f"\nDone. Total checked: {len(rows)} | Broken/Invalid: {broken}")


if __name__ == "__main__":
    check_links()
