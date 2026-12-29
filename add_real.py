"""
add_real.py - Interactive helper to add a real product with 2+ store URLs
to real_products.csv and import it directly into pricewise.db.
Run with: py add_real.py
"""

import csv
import os
from urllib.parse import urlparse
from import_real import CSV_PATH, ALLOWED_CATEGORIES, import_real_products, make_image_filename

CATEGORY_LIST = sorted(ALLOWED_CATEGORIES)
CSV_HEADERS = [
    "product_name",
    "category",
    "brand",
    "model",
    "description",
    "store",
    "price",
    "url",
    "image_filename",
]
COMMON_STORES = [
    "Amazon",
    "Flipkart",
    "Croma",
    "Reliance Digital",
    "Myntra",
    "Ajio",
    "Tata CLiQ",
    "Zepto",
]


def _ask_non_empty(prompt):
    """Prompt repeatedly until the user enters a non-empty value."""
    while True:
        val = input(prompt).strip()
        if val:
            return val
        print("  Please enter a value.")


def _pick_category():
    """Let the user choose an allow-listed category by number or name."""
    print("\nAvailable categories:")
    for idx, cat in enumerate(CATEGORY_LIST, start=1):
        print(f"  {idx}. {cat}")
    while True:
        choice = input("Pick category number or name: ").strip()
        if choice.isdigit():
            pos = int(choice) - 1
            if 0 <= pos < len(CATEGORY_LIST):
                return CATEGORY_LIST[pos]
        for cat in CATEGORY_LIST:
            if cat.lower() == choice.lower():
                return cat
        print("  Invalid category. Try a number from 1 to", len(CATEGORY_LIST))


def _ask_price():
    """Prompt until a positive numeric INR price is entered."""
    while True:
        raw = input("  Price in INR (e.g. 1499): ").replace(",", "").strip()
        try:
            price = round(float(raw), 2)
            if price > 0:
                return int(price) if price.is_integer() else price
        except ValueError:
            pass
        print("  Please enter a valid positive number.")


def _ask_url():
    """Prompt until a valid http/https URL is entered."""
    while True:
        url = input("  Direct product URL (https://...): ").strip()
        parsed = urlparse(url)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return url
        print("  Please paste a full URL starting with https:// or http://")


def main():
    print("=== Add Real Product to PriceWise ===")
    product_name = _ask_non_empty("Product name (e.g. Sony WH-1000XM5 Headphones): ")
    category = _pick_category()
    brand = _ask_non_empty("Brand (e.g. Sony): ")
    model = _ask_non_empty("Model (e.g. WH-1000XM5): ")
    description = _ask_non_empty("Short description: ")

    image_filename = make_image_filename(product_name)
    print("\nCommon stores:", ", ".join(COMMON_STORES))
    new_rows = []

    while True:
        print(f"\n--- Store Offer #{len(new_rows) + 1} ---")
        store = _ask_non_empty("  Store name (e.g. Amazon, Flipkart, Croma): ")
        price = _ask_price()
        url = _ask_url()
        new_rows.append(
            {
                "product_name": product_name,
                "category": category,
                "brand": brand,
                "model": model,
                "description": description,
                "store": store,
                "price": price,
                "url": url,
                "image_filename": image_filename,
            }
        )
        more = input("Add another store for this product? (y/n): ").strip().lower()
        if more not in ("y", "yes"):
            break

    file_exists = os.path.exists(CSV_PATH) and os.path.getsize(CSV_PATH) > 0
    with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        if not file_exists:
            writer.writeheader()
        writer.writerows(new_rows)

    print(f"\nSaved {len(new_rows)} offer(s) to {CSV_PATH}")
    import_real_products()


if __name__ == "__main__":
    main()
