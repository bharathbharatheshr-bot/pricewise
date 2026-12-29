"""
seed_catalog.py - Builds a clean, duplicate-free catalog of 330 real Indian-market
products (30 per category across all 11 categories), preserving verified direct-URL
products from real_products.csv.
Run with: py seed_catalog.py
"""

import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from import_real import import_real_products, make_image_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")

ALL_STORES = [
    ("Amazon", "retailer"),
    ("Flipkart", "retailer"),
    ("Myntra", "retailer"),
    ("Ajio", "retailer"),
    ("Croma", "retailer"),
    ("Reliance Digital", "retailer"),
    ("Tata CLiQ", "retailer"),
    ("BigBasket", "retailer"),
    ("Zepto", "retailer"),
]

CATEGORY_STORES = {
    "Mobiles": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Laptops": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Accessories": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Appliances": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Kitchen": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Fashion": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
    "Beauty": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ", "BigBasket"],
    "Groceries": ["BigBasket", "Amazon", "Flipkart", "Zepto"],
    "Home": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
    "Books": ["Amazon", "Flipkart", "Tata CLiQ"],
    "Sports": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
}


def _round_inr(raw_price):
    """Round approximate INR prices cleanly."""
    value = max(49, int(round(raw_price)))
    if value >= 10000:
        return int(round(value / 50.0) * 50)
    if value >= 1000:
        return int(round(value / 10.0) * 10)
    if value >= 200:
        return int(round(value / 5.0) * 5)
    return value


def _build_store_prices(base_price, product_index, store_count):
    """Generate distinct realistic INR price variations across stores."""
    spreads = [-0.040, -0.018, 0.005, 0.022, 0.039, 0.055]
    rotated = [spreads[(i + product_index) % len(spreads)] for i in range(store_count)]
    prices = []
    seen = set()
    for pct in rotated:
        candidate = _round_inr(base_price * (1.0 + pct))
        while candidate in seen:
            candidate += 10 if base_price >= 1000 else 5
        seen.add(candidate)
        prices.append(candidate)
    return prices


def _build_history_series(final_price, product_index, store_index):
    """Generate 10 price points over 27 days ending at the current offer price."""
    patterns = [
        [1.06, 1.05, 1.07, 1.04, 1.03, 1.05, 1.02, 1.01, 1.02, 1.00],
        [1.04, 1.06, 1.05, 1.03, 1.04, 1.02, 1.03, 1.01, 0.99, 1.00],
        [1.08, 1.06, 1.05, 1.06, 1.04, 1.02, 1.01, 1.02, 1.01, 1.00],
        [1.03, 1.04, 1.02, 1.05, 1.03, 1.01, 1.02, 1.00, 1.01, 1.00],
    ]
    pattern = patterns[(product_index + store_index) % len(patterns)]
    return [
        final_price if idx == len(pattern) - 1 else _round_inr(final_price * mult)
        for idx, mult in enumerate(pattern)
    ]


def _build_store_search_url(store_name, product_name):
    """Build a valid store search URL for the exact real product."""
    encoded = quote_plus(product_name)
    if store_name == "Amazon":
        return f"https://www.amazon.in/s?k={encoded}"
    if store_name == "Flipkart":
        return f"https://www.flipkart.com/search?q={encoded}"
    if store_name == "Myntra":
        slug = re.sub(r"[^a-z0-9]+", "-", product_name.lower()).strip("-") or "search"
        return f"https://www.myntra.com/{slug}?rawQuery={encoded}"
    if store_name == "Ajio":
        return f"https://www.ajio.com/search/?text={encoded}"
    if store_name == "Croma":
        return f"https://www.croma.com/searchB?q={encoded}"
    if store_name == "Reliance Digital":
        return f"https://www.reliancedigital.in/search?q={encoded}"
    if store_name == "Tata CLiQ":
        return f"https://www.tatacliq.com/search/?q={encoded}"
    if store_name == "BigBasket":
        return f"https://www.bigbasket.com/ps/?q={encoded}"
    if store_name == "Zepto":
        return f"https://www.zeptonow.com/search?query={encoded}"
    return f"https://www.amazon.in/s?k={encoded}"


# 545 real Indian-market products across all 11 categories.
# Combined with the 5 verified direct-URL products in real_products.csv:
# every category has exactly 50 unique real products (550 total).
REAL_CATALOG_PRODUCTS = [
    # --- Mobiles: 48 (+ 2 in real_products.csv = 50) ---
    ("Apple iPhone 15 (128GB Black)", "Mobiles", "Apple", "iPhone 15", "6.1-inch Super Retina XDR display, A16 Bionic chip, 48MP main camera.", 59900),
    ("Apple iPhone 16 Pro (128GB Desert Titanium)", "Mobiles", "Apple", "iPhone 16 Pro", "6.3-inch ProMotion OLED display, A18 Pro chip, 4K 120fps Dolby Vision.", 112900),
    ("Samsung Galaxy S24 5G (256GB)", "Mobiles", "Samsung", "SM-S921B", "6.2-inch Dynamic AMOLED 2X 120Hz display with Galaxy AI features.", 64999),
    ("Samsung Galaxy S24 FE 5G (128GB)", "Mobiles", "Samsung", "SM-S721B", "6.7-inch Dynamic AMOLED 2X, 50MP OIS triple camera, IP68 rating.", 44999),
    ("Samsung Galaxy A55 5G (128GB)", "Mobiles", "Samsung", "SM-A556E", "Metal frame, Gorilla Glass Victus+, 50MP OIS camera, 5000mAh battery.", 36999),
    ("Samsung Galaxy M15 5G (128GB)", "Mobiles", "Samsung", "SM-M156B", "90Hz Super AMOLED screen, 6000mAh battery, 50MP triple camera.", 12999),
    ("OnePlus 12R 5G (128GB)", "Mobiles", "OnePlus", "CPH2585", "Snapdragon 8 Gen 2, 120Hz ProXDR AMOLED, 5500mAh battery, 100W SUPERVOOC.", 38999),
    ("OnePlus 13R 5G (256GB)", "Mobiles", "OnePlus", "CPH2645", "Snapdragon 8 Gen 3, 6000mAh battery, 50MP telephoto triple camera.", 42999),
    ("OnePlus Nord 4 5G (128GB)", "Mobiles", "OnePlus", "CPH2661", "Metal unibody 5G phone with Snapdragon 7+ Gen 3 and 100W fast charge.", 27999),
    ("OnePlus Nord CE 4 Lite 5G (128GB)", "Mobiles", "OnePlus", "CPH2619", "5500mAh battery, 80W SUPERVOOC charge, 120Hz AMOLED display.", 19999),
    ("Redmi Note 13 5G (128GB)", "Mobiles", "Redmi", "2312DRAABI", "6.67-inch 120Hz AMOLED display, 108MP camera, 5000mAh battery.", 16999),
    ("Redmi Note 13 Pro 5G (128GB)", "Mobiles", "Redmi", "2312CRAD3I", "200MP OIS camera, Snapdragon 7s Gen 2, 1.5K 120Hz AMOLED screen.", 21999),
    ("Redmi 13C 5G (128GB)", "Mobiles", "Redmi", "23124RN87I", "Dimensity 6100+ 5G processor, 90Hz display, 50MP AI dual camera.", 10499),
    ("Realme Narzo 70 Pro 5G (128GB)", "Mobiles", "Realme", "RMX3868", "Sony IMX890 OIS camera, 67W SUPERVOOC fast charging, 120Hz AMOLED.", 18999),
    ("Realme GT 6T 5G (128GB)", "Mobiles", "Realme", "RMX3853", "Snapdragon 7+ Gen 3, 6000-nit LTPO AMOLED display, 120W charging.", 28999),
    ("Realme 12x 5G (128GB)", "Mobiles", "Realme", "RMX3998", "120Hz dynamic display, 45W SUPERVOOC charging, 5000mAh battery.", 11999),
    ("POCO X6 Pro 5G (256GB)", "Mobiles", "POCO", "2311DRK48I", "Dimensity 8300 Ultra, 1.5K 120Hz Flow AMOLED, 67W turbo charging.", 23999),
    ("POCO X6 Neo 5G (128GB)", "Mobiles", "POCO", "MZB0GGWIN", "Slim 7.69mm bezel-less 120Hz AMOLED phone with 108MP camera.", 13999),
    ("POCO M6 Pro 5G (128GB)", "Mobiles", "POCO", "23076PC4BI", "Snapdragon 4 Gen 2, 90Hz FHD+ display, 5000mAh battery.", 9999),
    ("iQOO Z9 5G (128GB)", "Mobiles", "iQOO", "I2302", "Dimensity 7200 5G, Sony IMX882 OIS camera, 120Hz AMOLED screen.", 18499),
    ("iQOO Neo 9 Pro 5G (256GB)", "Mobiles", "iQOO", "I2304", "Snapdragon 8 Gen 2, 144Hz LTPO AMOLED display, 120W FlashCharge.", 34999),
    ("Vivo T3 5G (128GB)", "Mobiles", "Vivo", "V2334", "Dimensity 7200, 120Hz AMOLED screen, 50MP Sony IMX882 OIS camera.", 18499),
    ("Vivo T3x 5G (128GB)", "Mobiles", "Vivo", "V2338", "Snapdragon 6 Gen 1, 6000mAh battery, dual stereo speakers.", 13499),
    ("Vivo V40 5G (128GB)", "Mobiles", "Vivo", "V2348", "ZEISS optics 50MP dual camera, 5500mAh battery, IP68 water resistance.", 33999),
    ("Motorola Edge 50 Fusion 5G (128GB)", "Mobiles", "Motorola", "PB300001IN", "144Hz pOLED curved display, Sony LYT-700C OIS camera, IP68 rating.", 21999),
    ("Motorola G85 5G (128GB)", "Mobiles", "Motorola", "PB290002IN", "6.67-inch 3D curved pOLED 120Hz display, 50MP OIS camera.", 16999),
    ("Nothing Phone (2a) 5G (128GB)", "Mobiles", "Nothing", "A142", "Glyph interface, Dimensity 7200 Pro, 50MP dual OIS camera.", 21999),
    ("Lava Blaze Curve 5G (128GB)", "Mobiles", "Lava", "LXX504", "3D curved 120Hz AMOLED display with Dimensity 7050 processor.", 17999),
    ("Apple iPhone 15 Plus (128GB Blue)", "Mobiles", "Apple", "MU103HN/A", "6.7-inch Super Retina XDR display, A16 Bionic, all-day battery.", 69900),
    ("Apple iPhone 16 Plus (128GB Ultramarine)", "Mobiles", "Apple", "MXUX3HN/A", "6.7-inch Super Retina XDR display, A18 chip, Camera Control button.", 84900),
    ("Samsung Galaxy S23 5G (128GB)", "Mobiles", "Samsung", "SM-S911B", "Snapdragon 8 Gen 2 for Galaxy, 50MP Nightography triple camera.", 42999),
    ("Samsung Galaxy S24 Ultra 5G (256GB)", "Mobiles", "Samsung", "SM-S928B", "Titanium frame, built-in S Pen, 200MP quad telephoto camera.", 119999),
    ("Samsung Galaxy A35 5G (128GB)", "Mobiles", "Samsung", "SM-A356E", "Gorilla Glass Victus+, 120Hz Super AMOLED, IP67 water resistance.", 27999),
    ("Samsung Galaxy F55 5G (128GB)", "Mobiles", "Samsung", "SM-E556B", "Vegan leather back, Snapdragon 7 Gen 1, 45W fast charging.", 24999),
    ("OnePlus 12 5G (256GB)", "Mobiles", "OnePlus", "CPH2573", "Snapdragon 8 Gen 3, 4th Gen Hasselblad camera, 5400mAh battery.", 59999),
    ("OnePlus 13 5G (256GB)", "Mobiles", "OnePlus", "CPH2649", "Snapdragon 8 Elite, 6000mAh Silicon-Carbon battery, IP68/IP69.", 69999),
    ("OnePlus Nord CE 4 5G (128GB)", "Mobiles", "OnePlus", "CPH2613", "Snapdragon 7 Gen 3, 100W SUPERVOOC charging, 5500mAh battery.", 22999),
    ("Redmi Note 13 Pro+ 5G (256GB)", "Mobiles", "Redmi", "23090RA98I", "Curved 1.5K AMOLED, 200MP OIS camera, 120W HyperCharge, IP68.", 27999),
    ("Redmi 12 5G (128GB)", "Mobiles", "Redmi", "23076RN4BI", "Crystal glass design, Snapdragon 4 Gen 2, 50MP AI dual camera.", 11999),
    ("Xiaomi 14 5G (512GB)", "Mobiles", "Xiaomi", "23127PN0CG", "Leica Summilux triple 50MP camera, Snapdragon 8 Gen 3, 6.36-inch LTPO.", 54999),
    ("Realme 13 Pro 5G (128GB)", "Mobiles", "Realme", "RMX3990", "Sony LYT-600 OIS camera, Monet-inspired design, 5200mAh battery.", 24999),
    ("Realme P1 5G (128GB)", "Mobiles", "Realme", "RMX3870", "Dimensity 7050, 120Hz AMOLED display, Phoenix design, 45W charge.", 14999),
    ("POCO F6 5G (256GB)", "Mobiles", "POCO", "24069PC21I", "Snapdragon 8s Gen 3, 1.5K 120Hz AMOLED, 90W turbo charging.", 26999),
    ("iQOO Z9s Pro 5G (128GB)", "Mobiles", "iQOO", "I2305", "Snapdragon 7 Gen 3, 3D curved 4500-nit AMOLED, 80W FlashCharge.", 24999),
    ("iQOO 12 5G (256GB)", "Mobiles", "iQOO", "I2220", "Snapdragon 8 Gen 3, 64MP periscope telephoto, 144Hz LTPO AMOLED.", 52999),
    ("Vivo V30 Pro 5G (256GB)", "Mobiles", "Vivo", "V2319", "ZEISS triple 50MP camera with Aura Light portrait, 80W charge.", 39999),
    ("Google Pixel 8a (128GB)", "Mobiles", "Google", "G6GPR", "Google Tensor G3, 64MP camera with Best Take & Magic Editor.", 42999),
    ("Motorola Edge 50 Pro 5G (256GB)", "Mobiles", "Motorola", "PB1G0002IN", "Pantone validated 144Hz pOLED display, 125W TurboPower charging.", 29999),

    # --- Laptops: 49 (+ 1 in real_products.csv = 50) ---
    ("Apple MacBook Air M2 13.6 inch (8GB 256GB)", "Laptops", "Apple", "MLXW3HN/A", "Apple M2 chip, 13.6-inch Liquid Retina display, fanless aluminum design.", 74990),
    ("Apple MacBook Air M3 13.6 inch (16GB 256GB)", "Laptops", "Apple", "MC8G4HN/A", "Apple M3 chip, 16GB unified memory, up to 18 hours battery life.", 94990),
    ("HP Pavilion 15 (13th Gen Intel i5)", "Laptops", "HP", "15-eg3027TU", "15.6-inch FHD IPS laptop, 16GB RAM, 512GB SSD, B&O audio.", 62990),
    ("HP 15s (12th Gen Intel Core i5 16GB)", "Laptops", "HP", "15s-fq5330TU", "15.6-inch FHD micro-edge anti-glare laptop with 512GB SSD.", 48990),
    ("HP 15s (AMD Ryzen 5 5500U 8GB)", "Laptops", "HP", "15s-eq2144AU", "15.6-inch FHD thin and light laptop with 512GB NVMe SSD.", 37990),
    ("HP Victus Gaming Laptop (RTX 3050)", "Laptops", "HP", "15-fa0666TX", "15.6-inch 144Hz FHD display, 12th Gen i5, 16GB RAM, RTX 3050.", 66990),
    ("HP Envy x360 14 OLED 2-in-1", "Laptops", "HP", "14-fc0078TU", "Convertible touchscreen laptop with Intel Core Ultra 5 and stylus support.", 96990),
    ("Lenovo IdeaPad Slim 3 (Ryzen 5)", "Laptops", "Lenovo", "82XQ008WIN", "15.6-inch FHD anti-glare display, 16GB LPDDR5, 512GB SSD.", 44990),
    ("Lenovo IdeaPad Slim 5 (13th Gen i5)", "Laptops", "Lenovo", "82XF003CIN", "16-inch WUXGA IPS display, metal body, 16GB RAM, 512GB SSD.", 59990),
    ("Lenovo LOQ 15 Gaming (Core i5 12th Gen)", "Laptops", "Lenovo", "15IAX9", "144Hz 100% sRGB display, 16GB DDR5, RTX 3050 6GB graphics.", 69990),
    ("Lenovo Yoga Slim 6 OLED (Core i5)", "Laptops", "Lenovo", "82WV005NIN", "14-inch WUXGA OLED 400-nit screen, Evo certified, 16GB RAM.", 68990),
    ("Lenovo ThinkPad E14 Gen 5 (Core i5)", "Laptops", "Lenovo", "21JKS0L000", "14-inch business laptop with spill-resistant keyboard and 16GB RAM.", 64990),
    ("Dell Inspiron 15 3520 (Core i5)", "Laptops", "Dell", "D560871WIN9B", "12th Gen i5, 120Hz WVA display, 16GB RAM, 512GB NVMe SSD.", 51990),
    ("Dell Inspiron 15 3530 (13th Gen i5)", "Laptops", "Dell", "IN3530I5", "15.6-inch 120Hz FHD display, 16GB RAM, 512GB SSD, Windows 11.", 54990),
    ("Dell Vostro 3520 (Core i3 12th Gen)", "Laptops", "Dell", "VN3520I3", "15.6-inch FHD laptop with 8GB RAM, 512GB SSD for everyday office tasks.", 35990),
    ("Dell G15 5530 Gaming Laptop (RTX 3050)", "Laptops", "Dell", "GN5530I5", "15.6-inch 120Hz display, 13th Gen i5-13450HX, 16GB DDR5, 1TB SSD.", 74990),
    ("ASUS Vivobook 16 (Core i5 12th Gen)", "Laptops", "ASUS", "X1605ZAC-MB541WS", "16-inch WUXGA 16:10 display, 16GB RAM, 512GB SSD, MS Office.", 53990),
    ("ASUS Vivobook 15 (Core i3 12th Gen)", "Laptops", "ASUS", "X1502ZA-EJ322WS", "15.6-inch FHD thin laptop with 8GB RAM, 512GB SSD and fingerprint.", 34990),
    ("ASUS Vivobook Go 15 OLED (Ryzen 5)", "Laptops", "ASUS", "E1504FA-LK542WS", "15.6-inch FHD OLED display, Ryzen 5 7520U, 16GB LPDDR5, 512GB SSD.", 47990),
    ("ASUS TUF Gaming F15 (RTX 3050)", "Laptops", "ASUS", "FX507ZC4-HN116WS", "15.6-inch 144Hz FHD display, Core i5-12500H, 16GB RAM, 90Wh battery.", 67990),
    ("ASUS Zenbook 14 OLED (Core Ultra 5)", "Laptops", "ASUS", "UX3405MA-QD552WS", "1.2kg ultrabook with 3K OLED 120Hz screen and 75Wh battery.", 92990),
    ("Acer Aspire Lite 15 (Ryzen 5)", "Laptops", "Acer", "AL15-41", "Metal body thin and light laptop with 16GB RAM and 512GB SSD.", 36990),
    ("Acer Aspire 5 (13th Gen Core i5)", "Laptops", "Acer", "A515-58M", "15.6-inch FHD IPS display, 16GB LPDDR5, 512GB SSD, Thunderbolt 4.", 49990),
    ("Acer Nitro V 15 Gaming (RTX 4050)", "Laptops", "Acer", "ANV15-51", "15.6-inch 144Hz IPS display, Core i5-13420H, 16GB DDR5, RTX 4050.", 74990),
    ("Acer Swift Go 14 OLED (Core Ultra 5)", "Laptops", "Acer", "SFG14-73", "14-inch 2.8K OLED display, 16GB RAM, 512GB SSD, 1.32kg weight.", 77990),
    ("MSI Modern 14 Thin & Light Laptop", "Laptops", "MSI", "C12M-459IN", "1.4kg ultraportable notebook, Core i5, 16GB RAM, 512GB SSD.", 41990),
    ("MSI Thin 15 Gaming (Core i5 RTX 2050)", "Laptops", "MSI", "B12UCX-1695IN", "15.6-inch 144Hz FHD display, 16GB RAM, 512GB NVMe SSD.", 51990),
    ("Samsung Galaxy Book4 (Core i5 16GB)", "Laptops", "Samsung", "NP750XGK-KS2IN", "15.6-inch FHD anti-glare metal laptop with 512GB SSD and RJ45 LAN.", 59990),
    ("Honor MagicBook X16 (Core i5 16GB)", "Laptops", "Honor", "BRN-F56", "16-inch Eye Comfort FullView IPS screen with 65W Type-C fast charge.", 43990),
    ("Apple MacBook Pro 14 M4 (16GB 512GB)", "Laptops", "Apple", "MW2U3HN/A", "Apple M4 chip, Liquid Retina XDR display, 3 Thunderbolt 4 ports.", 169900),
    ("HP Pavilion Plus 14 OLED (Core Ultra 5)", "Laptops", "HP", "14-ew1080TU", "14-inch 2.8K OLED 120Hz screen, 16GB LPDDR5x, 512GB SSD.", 84990),
    ("HP Aero 13 (Ryzen 7 16GB 1TB)", "Laptops", "HP", "13-bg0016AU", "Ultra-light under-1kg magnesium laptop with WQXGA IPS display.", 79990),
    ("HP 14s (12th Gen Intel Core i3 8GB)", "Laptops", "HP", "14s-dy5008TU", "14-inch FHD anti-glare compact student laptop with 512GB SSD.", 34990),
    ("HP Omen 16 Gaming (Ryzen 7 RTX 4060)", "Laptops", "HP", "16-xf0059AX", "16.1-inch 165Hz QHD display, 16GB DDR5, 1TB SSD, 8GB RTX 4060.", 114990),
    ("Lenovo IdeaPad Slim 3 (12th Gen i5)", "Laptops", "Lenovo", "82RK011EIN", "15.6-inch FHD thin laptop, 16GB RAM, 512GB SSD, Windows 11.", 46990),
    ("Lenovo IdeaPad Flex 5 2-in-1 (Ryzen 5)", "Laptops", "Lenovo", "82XX007LIN", "14-inch WUXGA IPS touchscreen convertible with Lenovo Digital Pen.", 58990),
    ("Lenovo Legion Slim 5 Gaming (Ryzen 7 RTX 4060)", "Laptops", "Lenovo", "82Y9008MIN", "16-inch WQXGA 165Hz display, 16GB DDR5, 1TB NVMe SSD.", 119990),
    ("Lenovo V15 G4 (Ryzen 5 7520U 8GB)", "Laptops", "Lenovo", "82YU00W7IN", "15.6-inch FHD business notebook with 512GB SSD and spill-resistant keys.", 32990),
    ("Dell Latitude 3440 (13th Gen Core i5)", "Laptops", "Dell", "LA3440I5", "14-inch FHD commercial laptop, 16GB RAM, 512GB SSD, ExpressCharge.", 57990),
    ("Dell XPS 13 (Core Ultra 7 16GB 512GB)", "Laptops", "Dell", "XPS9340", "13.4-inch InfinityEdge FHD+ CNC aluminum ultrabook.", 139990),
    ("Dell Inspiron 14 5440 (Core 5 120U)", "Laptops", "Dell", "IN5440I5", "14-inch 16:10 FHD+ display, 16GB DDR5, 512GB SSD, backlit keyboard.", 62990),
    ("ASUS Vivobook S 15 OLED (Core Ultra 5)", "Laptops", "ASUS", "S5506MA-MA552WS", "15.6-inch 3K 120Hz OLED laptop with RGB keyboard and 75Wh battery.", 89990),
    ("ASUS ROG Strix G16 Gaming (i7 RTX 4060)", "Laptops", "ASUS", "G614JV-N3474WS", "16-inch 165Hz ROG Nebula display, 16GB DDR5, 1TB PCIe 4.0 SSD.", 129990),
    ("ASUS Chromebook CM14 (MediaTek Kompanio)", "Laptops", "ASUS", "CM1402CM2A", "14-inch FHD ChromeOS laptop with 8GB RAM and 15-hour battery.", 22990),
    ("Acer Aspire 3 (Intel Core i3 N305)", "Laptops", "Acer", "A315-510P", "15.6-inch FHD lightweight laptop with 8GB LPDDR5 and 512GB SSD.", 28990),
    ("Acer Predator Helios Neo 16 (i7 RTX 4060)", "Laptops", "Acer", "PHN16-71", "16-inch WUXGA 165Hz display, Liquid Metal cooling, 16GB DDR5.", 119990),
    ("Acer TravelLite 14 (12th Gen Core i5)", "Laptops", "Acer", "TL14-52M", "1.34kg metal-body commercial laptop with 16GB RAM and 512GB SSD.", 44990),
    ("MSI Cyborg 15 Gaming (Core i5 RTX 4050)", "Laptops", "MSI", "A12VE-071IN", "Translucent chassis 144Hz FHD gaming laptop with 16GB DDR5.", 72990),
    ("Samsung Galaxy Book4 Pro (Core Ultra 5)", "Laptops", "Samsung", "NP940XGK-KS1IN", "14-inch 3K Dynamic AMOLED 2X touchscreen laptop, 16GB RAM.", 119990),

    # --- Accessories: 48 (+ 2 in real_products.csv = 50) ---
    ("boAt Rockerz 255 Pro+ Neckband Earphones", "Accessories", "boAt", "Rockerz-255-Pro+", "60-hour playback, ASAP fast charge, IPX7 water resistant.", 1099),
    ("boAt Nirvana Ion TWS Earbuds", "Accessories", "boAt", "Nirvana-Ion", "120-hour total playback, Crystal Bionic sound, dual EQ modes.", 1799),
    ("OnePlus Bullets Wireless Z2 Neckband", "Accessories", "OnePlus", "E305A", "30-hour battery, 12.4mm bass drivers, IP55 sweat resistant.", 1599),
    ("OnePlus Nord Buds 3 Pro TWS", "Accessories", "OnePlus", "E512A", "49dB Active Noise Cancellation, 12.4mm Titanized diaphragm drivers.", 2799),
    ("Realme Buds T310 TWS Earbuds", "Accessories", "Realme", "RMA2402", "46dB hybrid ANC, 40-hour playback, 360-degree spatial audio.", 2199),
    ("Sony WH-CH520 Wireless Headphones", "Accessories", "Sony", "WH-CH520", "50-hour battery life, multipoint Bluetooth connection, DSEE audio.", 3990),
    ("Sony WH-1000XM5 Wireless ANC Headphones", "Accessories", "Sony", "WH-1000XM5", "Industry-leading noise cancellation, 30-hour battery, 8 microphones.", 27990),
    ("JBL Tune 770NC Wireless Headphones", "Accessories", "JBL", "JBLT770NC", "Adaptive noise cancelling over-ear headphones with 70-hour battery.", 5499),
    ("JBL Flip 6 Portable Bluetooth Speaker", "Accessories", "JBL", "JBLFLIP6", "IP67 waterproof and dustproof speaker with 12 hours playtime.", 9499),
    ("boAt Stone 352 Bluetooth Speaker", "Accessories", "boAt", "Stone-352", "10W RMS stereo sound, IPX7 water resistance, 12-hour playback.", 1399),
    ("Noise ColorFit Pulse 3 Smartwatch", "Accessories", "Noise", "ColorFit-Pulse-3", "1.96-inch TFT display, Bluetooth calling, 100+ sports modes.", 1499),
    ("Fire-Boltt Ninja Call Pro Plus Smartwatch", "Accessories", "Fire-Boltt", "BSW053", "1.83-inch HD Bluetooth calling watch with AI voice assistant.", 1299),
    ("Amazfit GTR 4 New Smartwatch", "Accessories", "Amazfit", "A2166", "1.45-inch AMOLED display, dual-band GPS, Bluetooth calling.", 14999),
    ("Apple AirPods (4th Generation)", "Accessories", "Apple", "MXP63HN/A", "Personalized Spatial Audio, H2 chip, USB-C charging case.", 12490),
    ("Samsung Galaxy Buds FE", "Accessories", "Samsung", "SM-R400N", "Active Noise Cancellation, secure wingtip fit, 30-hour battery.", 5999),
    ("Mi Power Bank 3i 20000mAh", "Accessories", "Xiaomi", "PLM18ZM", "18W fast charging triple output power bank with 12-layer protection.", 2149),
    ("Anker PowerCore 10000mAh Power Bank", "Accessories", "Anker", "A1263", "Ultra-compact PowerIQ high-speed portable charger.", 1999),
    ("Ambrane 10000mAh Stylo Power Bank", "Accessories", "Ambrane", "Stylo-10K", "20W Power Delivery compact power bank made in India.", 999),
    ("Logitech K380s Pebble Keys 2 Keyboard", "Accessories", "Logitech", "920-011860", "Slim multi-device Bluetooth keyboard with Easy-Switch keys.", 2995),
    ("Logitech MX Master 3S Wireless Mouse", "Accessories", "Logitech", "910-006561", "8000 DPI Darkfield sensor, quiet clicks, MagSpeed scroll wheel.", 8995),
    ("Logitech G102 Light Sync Gaming Mouse", "Accessories", "Logitech", "910-005802", "8000 DPI gaming-grade optical sensor with customizable RGB.", 1495),
    ("SanDisk Ultra 128GB microSDXC Card", "Accessories", "SanDisk", "SDSQUNR-128G", "Up to 100MB/s transfer speed, A1 rated for smartphones and cameras.", 849),
    ("Samsung T7 1TB Portable External SSD", "Accessories", "Samsung", "MU-PC1T0T", "USB 3.2 Gen 2 NVMe external SSD up to 1050MB/s read speed.", 8499),
    ("TP-Link Archer C6 AC1200 Wi-Fi Router", "Accessories", "TP-Link", "Archer-C6", "Dual-band gigabit MU-MIMO router with 4 external antennas.", 2499),
    ("Portronics Konnect L 65W Type-C Cable", "Accessories", "Portronics", "POR-1607", "Tangle-free braided fast-charging USB-C to Type-C cable (1.2m).", 299),
    ("Apple 20W USB-C Power Adapter", "Accessories", "Apple", "MHJA3HN/A", "Fast compact USB-C wall charger for iPhone and iPad.", 1699),
    ("Boult Audio Z40 Wireless Earbuds", "Accessories", "Boult", "Z40-TWS", "60-hour battery, Zen ENC mic, Type-C fast charging.", 1199),
    ("Zebronics Zeb-Companion 107 Wireless Combo", "Accessories", "Zebronics", "ZEB-K5002MW", "Full-size wireless keyboard and optical mouse with nano receiver.", 999),
    ("Apple AirPods Pro (2nd Gen USB-C)", "Accessories", "Apple", "MTJV3HN/A", "2x Active Noise Cancellation, Adaptive Audio, MagSafe USB-C case.", 21990),
    ("Sony WF-C700N Wireless ANC Earbuds", "Accessories", "Sony", "WF-C700N", "Compact noise cancelling earbuds with multipoint connection and IPX4.", 7990),
    ("Sennheiser Accentum Wireless Headphones", "Accessories", "Sennheiser", "ACCENTUM", "50-hour battery life with hybrid ANC and Sennheiser signature sound.", 10990),
    ("Marshall Emberton II Portable Speaker", "Accessories", "Marshall", "1006234", "30+ hours portable playtime, IP67 dust and waterproof Bluetooth speaker.", 14999),
    ("JBL Go 4 Ultra-Portable Bluetooth Speaker", "Accessories", "JBL", "JBLGO4", "Pocket-sized IP67 waterproof speaker with Auracast support.", 3499),
    ("boAt Airdopes 131 TWS Earbuds", "Accessories", "boAt", "Airdopes-131", "60-hour total playback, IWP instant wake, Type-C charging.", 899),
    ("OnePlus Watch 2R WearOS Smartwatch", "Accessories", "OnePlus", "OPWWE234", "Dual-engine architecture, 100-hour battery, dual-frequency GPS.", 15999),
    ("Samsung Galaxy Watch6 (44mm Bluetooth)", "Accessories", "Samsung", "SM-R940", "Sapphire crystal AMOLED display, sleep coaching, body composition.", 19999),
    ("Noise Halo Plus 1.46-inch AMOLED Watch", "Accessories", "Noise", "WRB-SW-HALOPLUS", "Stainless steel finish, Always-On AMOLED display, BT calling.", 2999),
    ("Logitech C270 Digital HD Webcam", "Accessories", "Logitech", "960-000694", "720p widescreen video calling webcam with noise-reducing mic.", 2195),
    ("Logitech MK270r Wireless Keyboard & Mouse", "Accessories", "Logitech", "920-006313", "Full-size spill-resistant wireless keyboard and optical mouse combo.", 1495),
    ("HP K500F Backlit Membrane Gaming Keyboard", "Accessories", "HP", "7ZZ97AA", "Rainbow LED backlit metal-panel wired gaming keyboard.", 999),
    ("Razer DeathAdder Essential Gaming Mouse", "Accessories", "Razer", "RZ01-038501", "6400 DPI optical sensor ergonomic wired mouse with 5 buttons.", 1299),
    ("WD My Passport 2TB External Hard Drive", "Accessories", "Western Digital", "WDBYVG0020BBK", "Portable USB 3.2 external HDD with hardware encryption.", 6299),
    ("Seagate Expansion 1TB Portable HDD", "Accessories", "Seagate", "STKM1000400", "Plug-and-play USB 3.0 external hard drive for Windows and Mac.", 4599),
    ("SanDisk Extreme 256GB microSDXC Card", "Accessories", "SanDisk", "SDSQXA1-256G", "4K UHD V30 A2 high-speed memory card up to 190MB/s read.", 1899),
    ("TP-Link Tapo C200 Pan/Tilt Smart Camera", "Accessories", "TP-Link", "Tapo-C200", "1080p Full HD 360-degree home security Wi-Fi camera with night vision.", 1599),
    ("Spigen 65W GaN Dual Port Fast Charger", "Accessories", "Spigen", "ACH05279", "Compact USB-C PD 3.0 GaN wall adapter for laptops and phones.", 2499),
    ("Belkin 4-Socket Surge Protector Strip (2m)", "Accessories", "Belkin", "F9E400zb2M", "525-Joule surge protection power strip with heavy-duty cable.", 1199),
    ("Duracell 20000mAh 22.5W Fast Power Bank", "Accessories", "Duracell", "PB20K-22W", "Triple port USB-C PD and USB-A fast-charging portable charger.", 2499),

    # --- Appliances: 50 ---
    ("Voltas 1.5 Ton 3 Star Split Inverter AC", "Appliances", "Voltas", "183V-Vectra-Prism", "4-in-1 adjustable mode split AC with copper condenser.", 32990),
    ("LG 1.5 Ton 5 Star Dual Inverter Split AC", "Appliances", "LG", "TS-Q19YNZE", "AI Convertible 6-in-1 cooling, VIRAAT mode, HD filter with anti-virus.", 44990),
    ("Daikin 1.5 Ton 3 Star Inverter Split AC", "Appliances", "Daikin", "MTKL50U", "Dew Clean technology, PM 2.5 filter, 100% copper coil.", 36990),
    ("Blue Star 1.5 Ton 3 Star Inverter Split AC", "Appliances", "Blue Star", "IC318YNU", "5-in-1 convertible cooling with turbo cool and copper condenser.", 35490),
    ("LG 7kg 5 Star Front Load Washing Machine", "Appliances", "LG", "FHM1207SDM", "Inverter Direct Drive motor with 6 Motion DD and Hygiene Steam.", 27990),
    ("Bosch 7kg 5 Star Front Load Washing Machine", "Appliances", "Bosch", "WAJ2416SIN", "EcoSilence Drive, Anti-Tangle, and Steam Anti-Bacteria wash.", 29990),
    ("Samsung 7kg EcoBubble Top Load Washer", "Appliances", "Samsung", "WA70BG4441YY", "Digital Inverter motor, soft closing door, EcoBubble technology.", 18490),
    ("Whirlpool 7kg 5 Star Royal Top Load Washer", "Appliances", "Whirlpool", "30279", "ZPF technology fills tub faster even at low water pressure.", 15290),
    ("Whirlpool 240L Triple Door Refrigerator", "Appliances", "Whirlpool", "FP-263D-PROTTON", "Frost-free three-door fridge with active fresh zone.", 25490),
    ("Samsung 236L 3 Star Digital Inverter Fridge", "Appliances", "Samsung", "RT28C3053S8", "Convertible double-door refrigerator with 20-year compressor warranty.", 24490),
    ("LG 242L 3 Star Smart Inverter Refrigerator", "Appliances", "LG", "GL-I292RPZX", "Door Cooling+ double-door fridge with toughened glass shelves.", 25490),
    ("Haier 190L 4 Star Direct Cool Single Door Fridge", "Appliances", "Haier", "HED-204DS-P", "1 Hour Icing technology with stabilizer-free operation.", 14790),
    ("Samsung 43-inch Crystal 4K Vivid Smart TV", "Appliances", "Samsung", "UA43DUE70BKLXL", "4K UHD Crystal Processor, HDR10+, Tizen OS smart TV.", 30990),
    ("LG 43-inch 4K Ultra HD Smart LED TV", "Appliances", "LG", "43UR7500PSC", "a5 AI Processor 4K Gen6, WebOS, HDR10 and Filmmaker Mode.", 31990),
    ("Xiaomi X Series 43-inch 4K Google TV", "Appliances", "Xiaomi", "L43M8-A2IN", "4K Dolby Vision display, 30W Dolby Audio speakers, Google TV.", 25999),
    ("Sony Bravia 55-inch 4K Ultra HD Google TV", "Appliances", "Sony", "KD-55X74L", "X1 4K Processor, Live Color, 20W Open Baffle Dolby Audio speakers.", 54990),
    ("IFB 23L Convection Microwave Oven", "Appliances", "IFB", "23SC3", "71 auto-cook menus, steam clean, child safety lock.", 10490),
    ("Samsung 28L SlimFry Convection Microwave", "Appliances", "Samsung", "MC28A5013AK", "Ceramic enamel cavity, curd making, tandoor & grill modes.", 12290),
    ("LG 20L Solo Microwave Oven", "Appliances", "LG", "MS2043DB", "i-Wave technology, anti-bacterial cavity, 44 auto-cook menus.", 6490),
    ("Kent Grand RO+UV+UF Water Purifier", "Appliances", "Kent", "11099", "8-litre wall-mounted purifier with TDS control and mineral retention.", 15999),
    ("Aquaguard Marvel NXT RO+UV+Taste Adjuster", "Appliances", "Aquaguard", "GWPBMRNXT", "Active Copper & Zinc Booster technology with 6.2L storage tank.", 11999),
    ("Pureit Eco Water Saver RO+UV+MF Purifier", "Appliances", "Pureit", "ECO-RO-10L", "10-litre mineral-enriched purifier with high water recovery.", 12499),
    ("Havells Instanio 3L Instant Water Heater", "Appliances", "Havells", "GHWAIDPWB003", "3000W copper heating element with color-changing LED ring.", 3499),
    ("AO Smith HSE-VAS-X-015 15L Geyser", "Appliances", "AO Smith", "HSE-VAS-15", "Blue Diamond glass-lined tank, 5-star BEE rated storage geyser.", 7199),
    ("Bajaj New Shakti Neo 15L Vertical Water Heater", "Appliances", "Bajaj", "150809", "Titanium armour inner tank with swirl flow technology.", 5999),
    ("Crompton Aura Prime 1200mm Ceiling Fan", "Appliances", "Crompton", "CF-AURA-48", "Anti-dust high-speed ceiling fan with double ball bearing.", 2599),
    ("Atomberg Renesa 1200mm BLDC Ceiling Fan", "Appliances", "Atomberg", "RENESA-1200", "28W energy-saving BLDC motor fan with smart remote control.", 3599),
    ("Usha Mist Air Icy Pedestal Fan (400mm)", "Appliances", "Usha", "MA-ICY-400", "Aerodynamic 3-blade high air delivery fan with thermal overload guard.", 2799),
    ("Philips Air Purifier AC0920/60 (HEPA)", "Appliances", "Philips", "AC0920/60", "NanoProtect HEPA captures 99.97% particles, covers 300 sq ft.", 8999),
    ("Eureka Forbes Quick Clean DX Vacuum Cleaner", "Appliances", "Eureka Forbes", "GFEFCVQCDX", "1200W powerful suction dry vacuum cleaner with dust bag full indicator.", 3499),
    ("Carrier 1.5 Ton 3 Star AI Flexicool Inverter AC", "Appliances", "Carrier", "CAI18ES3R34F0", "6-in-1 Flexicool convertible split AC with dual filtration.", 33990),
    ("Panasonic 1.5 Ton 5 Star Wi-Fi Inverter AC", "Appliances", "Panasonic", "CS-NU18ZKY5W", "Miraie smart Wi-Fi AC with True AI mode and PM 0.1 filter.", 43990),
    ("Hitachi 1.5 Ton 3 Star Xpandable+ Inverter AC", "Appliances", "Hitachi", "RAS.G318PCBISF", "Ice Clean frost-wash technology split AC with 100% copper.", 36990),
    ("IFB 8kg 5 Star AI Front Load Washing Machine", "Appliances", "IFB", "EXECUTIVE-VXG", "9 Swirl wash, Power Steam, Eco Inverter motor, built-in heater.", 35990),
    ("Samsung 8kg 5 Star AI EcoBubble Front Load Washer", "Appliances", "Samsung", "WW80T504DAN1TL", "AI Control, Hygiene Steam, Digital Inverter motor with Wi-Fi.", 36990),
    ("Whirlpool 7.5kg 5 Star StainWash Pro Washer", "Appliances", "Whirlpool", "SW-PRO-H75", "Built-in heater removes 50+ tough stains with 6th Sense tech.", 19990),
    ("Bosch 13 Place Settings Dishwasher", "Appliances", "Bosch", "SMS66GI01I", "Intensive Kadhai 70C wash program designed for Indian cookware.", 41990),
    ("LG 260L 3 Star Frost-Free Double Door Fridge", "Appliances", "LG", "GL-S292RDSX", "Smart Inverter compressor with Multi Air Flow cooling.", 26990),
    ("Godrej 223L 2 Star Nano Shield Inverter Fridge", "Appliances", "Godrej", "RT-EONVALOR-260B", "Cool Balance technology double-door frost-free refrigerator.", 21490),
    ("Whirlpool 184L 4 Star Direct Cool Single Door Fridge", "Appliances", "Whirlpool", "205-WDE-ROY", "Insulated capillary tech retains cooling for up to 9 hours.", 13990),
    ("TCL 43-inch P655 4K Ultra HD Google TV", "Appliances", "TCL", "43P655", "Metallic bezel-less 4K HDR10 TV with AiPQ processor and Dolby Audio.", 23990),
    ("Hisense 55-inch E6N 4K Ultra HD Google TV", "Appliances", "Hisense", "55E6N", "Dolby Vision HDR, 24W Dolby Atmos sound, MEMC smooth motion.", 34999),
    ("LG 32-inch HD Ready Smart LED TV", "Appliances", "LG", "32LM563BPTC", "WebOS smart TV with quad-core processor and Dynamic Color.", 13990),
    ("Bajaj 20L Grill Microwave Oven", "Appliances", "Bajaj", "2005ETB", "20-litre mechanical control grill & defrost microwave.", 5999),
    ("Morhpy Richards 25L Digital Oven Toaster Griller", "Appliances", "Morphy Richards", "25-RSS", "2000W motorized rotisserie OTG with stainless steel body.", 6999),
    ("Livpure GLO PRO++ RO+UV+UF Water Purifier", "Appliances", "Livpure", "LIV-GLOPRO-PP", "7-litre storage water purifier with 7-stage purification.", 8499),
    ("Havells Fabio 15L Storage Water Heater", "Appliances", "Havells", "GHWFABRWH015", "Feroglas heavy-duty tank with whirlflow technology.", 7499),
    ("Racold Eterno Pro 25L 5 Star Water Heater", "Appliances", "Racold", "ETERNO-PRO-25", "Titanium Plus enamel tank with Smart Bath Logic energy saving.", 8999),
    ("Orient Electric Wendy 1200mm Ceiling Fan", "Appliances", "Orient Electric", "WENDY-1200", "Metallic finish double ball-bearing high-air-thrust ceiling fan.", 2699),
    ("Dyson V8 Absolute Cordless Vacuum Cleaner", "Appliances", "Dyson", "V8-ABSOLUTE", "115 AW powerful fade-free suction with Motorbar cleaner head.", 32900),

    # --- Books: 50 ---
    ("Atomic Habits (Paperback by James Clear)", "Books", "Random House", "ISBN-9781847941831", "Proven framework for building good habits and breaking bad ones.", 499),
    ("The Psychology of Money (Morgan Housel)", "Books", "Jaico Publishing", "ISBN-9789390166268", "Timeless lessons on wealth, greed, and personal happiness.", 299),
    ("Ikigai: The Japanese Secret to a Long Life", "Books", "Penguin India", "ISBN-9781786330895", "Guide to finding purpose, joy, and balance in everyday life.", 349),
    ("Rich Dad Poor Dad (Robert T. Kiyosaki)", "Books", "Plata Publishing", "ISBN-9781612681139", "Personal finance classic on assets, liabilities, and financial literacy.", 350),
    ("Deep Work (Cal Newport)", "Books", "Piatkus", "ISBN-9780349413686", "Rules for focused success in a distracted digital world.", 399),
    ("The Alchemist (Paulo Coelho)", "Books", "HarperCollins", "ISBN-9788172234980", "Beloved fable about following your dreams across the desert.", 275),
    ("Wings of Fire: An Autobiography (A.P.J. Abdul Kalam)", "Books", "Universities Press", "ISBN-9788173711466", "Inspiring life story of India's Missile Man and former President.", 325),
    ("Ignited Minds (A.P.J. Abdul Kalam)", "Books", "Penguin India", "ISBN-9780143424123", "Kalam's vision on unleashing the power within India's youth.", 220),
    ("Do It Today (Darius Foroux)", "Books", "Penguin India", "ISBN-9780143452126", "Practical strategies to overcome procrastination and improve productivity.", 185),
    ("The Subtle Art of Not Giving a F*ck", "Books", "HarperCollins", "ISBN-9780062641540", "Mark Manson's counterintuitive approach to living a good life.", 360),
    ("Sapiens: A Brief History of Humankind", "Books", "Vintage", "ISBN-9780099590088", "Yuval Noah Harari's sweeping history of the human species.", 499),
    ("Think Like a Monk (Jay Shetty)", "Books", "HarperCollins", "ISBN-9780008386429", "Train your mind for peace and purpose every day.", 399),
    ("The Power of Your Subconscious Mind", "Books", "Fingerprint Publishing", "ISBN-9788192910963", "Joseph Murphy's classic guide to mindset and positive thinking.", 149),
    ("Zero to One (Peter Thiel)", "Books", "Virgin Books", "ISBN-9780753555194", "Notes on startups, innovation, and how to build the future.", 420),
    ("The Lean Startup (Eric Ries)", "Books", "Portfolio Penguin", "ISBN-9780670921607", "How modern entrepreneurs use continuous innovation to build businesses.", 499),
    ("Cracking the Coding Interview (Gayle Laakmann McDowell)", "Books", "CareerCup", "ISBN-9780984782857", "189 programming questions and solutions for software interviews.", 799),
    ("Python Crash Course (3rd Edition, Eric Matthes)", "Books", "No Starch Press", "ISBN-9781718502703", "Hands-on, project-based introduction to Python programming.", 2499),
    ("Designing Data-Intensive Applications (Martin Kleppmann)", "Books", "O'Reilly / Shroff", "ISBN-9789352135240", "The big ideas behind reliable, scalable, and maintainable systems.", 1599),
    ("Clean Code (Robert C. Martin)", "Books", "Pearson India", "ISBN-9789332518452", "Handbook of agile software craftsmanship and readable code.", 699),
    ("Let Us C (Yashavant Kanetkar)", "Books", "BPB Publications", "ISBN-9789355512772", "Classic Indian computer science textbook on C programming.", 395),
    ("Indian Polity (M. Laxmikanth, 7th Edition)", "Books", "McGraw Hill", "ISBN-9789355325396", "Comprehensive reference book on Indian Constitution and governance.", 780),
    ("Quantitative Aptitude (R.S. Aggarwal)", "Books", "S. Chand", "ISBN-9789352832163", "Popular competitive exam preparation book for aptitude and math.", 650),
    ("Parva (Kannada Novel by S.L. Bhyrappa)", "Books", "Sahitya Bhandara", "ISBN-KN-901", "Renowned Kannada epic retelling of the Mahabharata.", 450),
    ("Malegalalli Madumagalu (Kannada Novel by Kuvempu)", "Books", "Udayaravi Prakashana", "ISBN-KN-902", "Classic Kannada literary masterpiece set in the Malnad hills.", 520),
    ("Jugari Cross (Kannada Novel by Poornachandra Tejaswi)", "Books", "Pustaka Prakashana", "ISBN-KN-903", "Gripping Kannada thriller set in the Western Ghats.", 260),
    ("Mookajjiya Kanasugalu (Shivaram Karanth)", "Books", "Sapna Book House", "ISBN-KN-904", "Jnanpith Award-winning Kannada philosophical novel.", 240),
    ("Karma (Sadhguru)", "Books", "Penguin Ananda", "ISBN-9780143452676", "A Yogi's guide to crafting your destiny.", 250),
    ("Classmate Long Notebook Single Line (Pack of 6)", "Books", "Classmate", "CLM-NB-172", "172-page eco-friendly smooth white paper notebooks.", 360),
    ("Camlin Scholar Mathematical Geometry Box", "Books", "Camlin", "CAM-GEO-01", "Rust-resistant compass, divider, protractor, and set squares.", 145),
    ("Nataraj HB Pencils Value Pack (20 Pencils)", "Books", "Nataraj", "NAT-HB-20", "Bonded lead pencils with erasers and sharpeners.", 150),
    ("Man's Search for Meaning (Viktor E. Frankl)", "Books", "Rider", "ISBN-9781846041242", "Classic memoir and psychological exploration of finding purpose.", 249),
    ("How to Win Friends and Influence People (Dale Carnegie)", "Books", "Fingerprint Publishing", "ISBN-9788175993013", "Timeless interpersonal communication and leadership principles.", 149),
    ("Thinking, Fast and Slow (Daniel Kahneman)", "Books", "Penguin", "ISBN-9780141033570", "Nobel laureate's guide to the two systems that drive human thought.", 499),
    ("The 7 Habits of Highly Effective People", "Books", "Simon & Schuster", "ISBN-9781471195709", "Stephen R. Covey's enduring framework for personal effectiveness.", 449),
    ("The Almanack of Naval Ravikant (Eric Jorgenson)", "Books", "HarperCollins", "ISBN-9789354229053", "Curated wisdom on wealth creation, decision-making, and happiness.", 299),
    ("Same As Ever (Morgan Housel)", "Books", "Jaico Publishing", "ISBN-9788196605353", "24 stories about timeless human behaviors that never change.", 349),
    ("Meditations (Marcus Aurelius)", "Books", "Fingerprint Publishing", "ISBN-9789389931327", "Stoic reflections on resilience, duty, and calm leadership.", 139),
    ("The Bhagavad Gita (Eknath Easwaran Translation)", "Books", "Jaico Publishing", "ISBN-9788184955873", "Accessible English translation with commentary on timeless wisdom.", 275),
    ("To Kill a Mockingbird (Harper Lee)", "Books", "Arrow Books", "ISBN-9781784752637", "Pulitzer Prize-winning classic novel on justice and empathy.", 325),
    ("1984 (George Orwell)", "Books", "Fingerprint Publishing", "ISBN-9788175993846", "Iconic dystopian novel on surveillance, truth, and freedom.", 149),
    ("The Kite Runner (Khaled Hosseini)", "Books", "Bloomsbury India", "ISBN-9781526604736", "Moving story of friendship, betrayal, and redemption in Afghanistan.", 399),
    ("White Nights (Fyodor Dostoevsky)", "Books", "Penguin Classics", "ISBN-9780241252086", "Poignant short classic set over four nights in St. Petersburg.", 175),
    ("Automate the Boring Stuff with Python (Al Sweigart)", "Books", "No Starch Press", "ISBN-9781593279929", "Practical Python programming guide for everyday automation tasks.", 2299),
    ("Fluent Python (2nd Edition, Luciano Ramalho)", "Books", "O'Reilly / Shroff", "ISBN-9789355421036", "Deep dive into idiomatic Python data structures, functions, and async.", 2499),
    ("Operating System Concepts (Silberschatz)", "Books", "Wiley India", "ISBN-9789354643101", "Standard university textbook on OS processes, memory, and scheduling.", 899),
    ("Computer Networking: A Top-Down Approach", "Books", "Pearson India", "ISBN-9789356061316", "Kurose & Ross comprehensive guide to Internet protocols and networks.", 949),
    ("Objective General English (S.P. Bakshi)", "Books", "Arihant", "ISBN-9789325293687", "Comprehensive grammar, vocabulary, and practice book for exams.", 340),
    ("Oxford Student Atlas for India (4th Edition)", "Books", "Oxford University Press", "ISBN-9780190123161", "Updated physical, political, and thematic maps for Indian exams.", 295),
    ("Samskara (Kannada Classic by U.R. Ananthamurthy)", "Books", "Manohara Grantha Mala", "ISBN-KN-905", "Celebrated Kannada modernist novel on tradition and inner conflict.", 220),
    ("Karvalo (Kannada Novel by Poornachandra Tejaswi)", "Books", "Pustaka Prakashana", "ISBN-KN-906", "Beloved Kannada classic blending nature, curiosity, and humor.", 230),

    # --- Kitchen: 50 ---
    ("Prestige Svachh 5L Aluminium Pressure Cooker", "Kitchen", "Prestige", "20256", "Deep lid spillage control cooker with metallic safety plug.", 1749),
    ("Prestige 1.5L Electric Kettle (PKOSS)", "Kitchen", "Prestige", "PKOSS-1.5", "1500W stainless steel automatic shut-off kettle.", 749),
    ("Prestige PIC 20 1600W Induction Cooktop", "Kitchen", "Prestige", "PIC-20", "Push-button Indian menu presets with aerodynamic cooling system.", 1999),
    ("Hawkins Contura Black 3L Pressure Cooker", "Kitchen", "Hawkins", "CB30", "Hard-anodized curved body cooker for easy stirring and quick heat.", 2149),
    ("Hawkins Classic 5L Aluminium Pressure Cooker", "Kitchen", "Hawkins", "CL50", "Inside-fitting safety lid pressure cooker for 5–7 persons.", 1950),
    ("Bajaj GX-8 750W Mixer Grinder", "Kitchen", "Bajaj", "410519", "3 stainless steel jars with 2-in-1 functional blades and motor guard.", 3199),
    ("Philips HL7756 750W Mixer Grinder", "Kitchen", "Philips", "HL7756/00", "Turbo motor with 3 stainless steel jars for tough Indian grinding.", 3699),
    ("Preethi Blue Leaf Diamond 750W Mixie", "Kitchen", "Preethi", "MG-214", "Vega W5 motor with 3 jars and flexi-lid for South Indian batters.", 4299),
    ("Sujata Dynamix 900W Mixer Grinder", "Kitchen", "Sujata", "DX-900", "Heavy-duty double ball bearing motor with 3 stainless jars.", 5699),
    ("Philips HD9200/90 Digital Air Fryer (4.1L)", "Kitchen", "Philips", "HD9200/90", "Rapid Air technology for frying with up to 90% less fat.", 6999),
    ("INALSA Air Fryer Crispy Fry 4.2L", "Kitchen", "INALSA", "CRISPY-FRY", "1400W hot air fryer with adjustable timer and temperature dial.", 3999),
    ("AGARO Regency 12L Air Fryer Oven", "Kitchen", "AGARO", "33677", "1800W rotisserie & dehydrator oven with digital LED touchscreen.", 8499),
    ("Pigeon Favourite 2-Burner Glass Gas Cooktop", "Kitchen", "Pigeon", "12412", "Toughened black glass top with high-efficiency brass burners.", 2399),
    ("Butterfly Smart Glass 3-Burner Gas Stove", "Kitchen", "Butterfly", "Smart-3B", "Spill-proof toughened glass cooktop with heavy-duty pan supports.", 3499),
    ("Milton Thermosteel Flip Lid Flask (1000ml)", "Kitchen", "Milton", "EC-TMS-FIS-0046", "24-hour hot and cold vacuum insulated stainless steel water bottle.", 1049),
    ("Milton Executive Lunch Box Set (3 Containers)", "Kitchen", "Milton", "EXEC-3", "Insulated soft jacket tiffin with leakproof stainless containers.", 749),
    ("Cello Checkers Airtight Container Set (18 Pcs)", "Kitchen", "Cello", "CHKR-18", "BPA-free food-grade pantry storage canisters with stainless lids.", 1399),
    ("Borosil Klip-n-Store Glass Lunch Box Set", "Kitchen", "Borosil", "BLB-3PK", "Microwave-safe borosilicate glass containers with insulated bag.", 1199),
    ("Borosil Classic Glass Mixing Bowl Set (3 Pcs)", "Kitchen", "Borosil", "BMB-3", "Oven and microwave-safe borosilicate glass serving & mixing bowls.", 849),
    ("Signoraware Best Lunch Box Set (4 Containers)", "Kitchen", "Signoraware", "SG-412", "Air-tight microwave-safe plastic tiffin containers with bag.", 699),
    ("Wonderchef Granite Non-Stick Dosa Tawa (28cm)", "Kitchen", "Wonderchef", "63153821", "PFOA-free 5-layer granite finish induction-friendly dosa tawa.", 1199),
    ("Prestige Omega Deluxe Granite Fry Pan (240mm)", "Kitchen", "Prestige", "36304", "5-layer non-stick cookware suitable for gas and induction.", 949),
    ("Hawkins Futura Non-Stick Deep-Fry Kadhai (2.5L)", "Kitchen", "Hawkins", "NK25G", "Toughened glass lid with rosewood-finish handles.", 1899),
    ("Pigeon Handy Mini Vegetable Chopper (400ml)", "Kitchen", "Pigeon", "14596", "3 stainless steel blades pull-cord manual vegetable & onion chopper.", 229),
    ("Kent 16051 150W Hand Blender", "Kitchen", "Kent", "16051", "Variable speed control stainless steel immersion blender.", 1149),
    ("Bajaj ATX 4 750W 2-Slice Pop-Up Toaster", "Kitchen", "Bajaj", "470108", "6-step variable browning control with removable crumb tray.", 1399),
    ("Prestige PGMFD 01 Sandwich Grill Maker", "Kitchen", "Prestige", "PGMFD-01", "800W fixed grill plates with non-stick heating surface.", 1299),
    ("Morphy Richards Europa Drip Coffee Maker", "Kitchen", "Morphy Richards", "350011", "600W 6-cup coffee brewer with anti-drip warming plate.", 2199),
    ("Nescafe E Smart Personal Coffee Maker", "Kitchen", "Nescafe", "E-SMART", "App-enabled heated travel mug coffee brewer.", 4499),
    ("Vinod Platinum Triply Stainless Steel Frypan (24cm)", "Kitchen", "Vinod", "PTF-24", "3-layer SAS metal construction for even cooking and induction use.", 1649),
    ("Prestige Popular 3L Aluminium Pressure Cooker", "Kitchen", "Prestige", "10003", "Virgin aluminium body with gasket release safety system.", 1199),
    ("Hawkins Miss Mary 3.5L Pressure Cooker", "Kitchen", "Hawkins", "MM35", "Dependable everyday pressure cooker with leakproof inside lid.", 1299),
    ("Butterfly Rapid 4-Jar 750W Mixer Grinder", "Kitchen", "Butterfly", "RAPID-750", "750W heavy-duty motor with juicer jar and 3 stainless steel jars.", 3149),
    ("Preethi Zodiac MG-218 750W Mixer Grinder", "Kitchen", "Preethi", "MG-218", "5-jar master chef food processor jar for chopping, kneading, and slicing.", 7999),
    ("Bosch TrueMixx Pro 1000W Mixer Grinder", "Kitchen", "Bosch", "MGM8842MIN", "Stone Pounding Technology for authentic coarse Indian masalas.", 6499),
    ("Pigeon Amaze Plus 1.5L Electric Kettle", "Kitchen", "Pigeon", "14155", "1500W stainless steel electric kettle with auto cut-off.", 599),
    ("Philips HD9318/20 1.7L Electric Kettle", "Kitchen", "Philips", "HD9318/20", "Food-grade stainless kettle with spring lid and micro-mesh filter.", 1699),
    ("Bajaj Majesty ICX Neo 1600W Induction Cooktop", "Kitchen", "Bajaj", "740090", "Tactile switch induction stove with 7 pre-set cooking menus.", 1899),
    ("Philips Viva Collection HD4928/01 Induction", "Kitchen", "Philips", "HD4928/01", "2100W microcrystal plate induction cooktop with touch controls.", 3199),
    ("Wonderchef Nutri-Blend 400W Mixer & Blender", "Kitchen", "Wonderchef", "63152293", "Compact 22000 RPM smoothie maker and dry spice grinder.", 2699),
    ("Nutribullet Pro 900W Personal Blender", "Kitchen", "Nutribullet", "NB9-0701", "High-torque nutrient extractor blender with 2 BPA-free cups.", 6999),
    ("Borosil Chef Delite 300W Electric Chopper", "Kitchen", "Borosil", "BCH30DBB11", "Dual stainless steel blades compact vegetable & dry fruit chopper.", 1799),
    ("Milton Duo Deluxe 1000ml Thermosteel Bottle", "Kitchen", "Milton", "DUO-DLX-1L", "24-hour hot/cold vacuum insulated leakproof flask.", 1099),
    ("Cello Puro Steel-X Benz Water Bottle (900ml)", "Kitchen", "Cello", "PURO-900", "Inner stainless steel outer BPA-free insulated gym & office bottle.", 399),
    ("Tupperware Aquasafe Plastic Bottles (1L Set of 4)", "Kitchen", "Tupperware", "TUP-AQ-4", "Spill-proof ergonomic fridge water bottles in assorted colors.", 1149),
    ("Meyer Select Stainless Steel Stockpot with Lid (24cm)", "Kitchen", "Meyer", "MEY-SP-24", "Nickel-free stainless steel induction pot with tempered glass lid.", 2899),
    ("Hawkins Futura Hard Anodised Flat Tawa (26cm)", "Kitchen", "Hawkins", "FT26", "4.88mm thick fast-heating chapati & paratha tawa.", 1299),
    ("Cello Prima Induction Base Non-Stick Cookware Set (3 Pcs)", "Kitchen", "Cello", "PRIMA-3PC", "Frypan, kadhai with lid, and dosa tawa gift set.", 1699),
    ("Solimo Stainless Steel Kitchen Knife Set (4 Pcs)", "Kitchen", "Amazon Brand - Solimo", "SOL-KNF-4", "Full-tang sharp stainless steel chef, utility, and paring knives.", 449),
    ("Hario V60 Ceramic Coffee Dripper (Size 02)", "Kitchen", "Hario", "VDC-02W", "Spiral-ribbed Japanese pour-over ceramic coffee filter cone.", 1899),

    # --- Fashion: 50 ---
    ("Nike Revolution 7 Men's Running Shoes", "Fashion", "Nike", "FB2207", "Plush foam midsole cushioning and breathable mesh running sneakers.", 3395),
    ("Adidas Galaxy 6 Men's Running Shoes", "Fashion", "Adidas", "GW4138", "Cloudfoam midsole everyday running shoes with OrthoLite sockliner.", 3499),
    ("Puma Softride Enzo Evo Running Shoes", "Fashion", "Puma", "377048", "Softride cushioning with moulded synthetic midfoot cage.", 3299),
    ("Skechers Go Walk Flex Men's Walking Shoes", "Fashion", "Skechers", "216491", "Air-Cooled Memory Foam insole with ULTRA GO lightweight cushioning.", 4299),
    ("Woodland Men's Camel Leather Outdoor Shoes", "Fashion", "Woodland", "GC-1865115", "Nubuck leather trekking and casual shoes with rugged lug sole.", 3299),
    ("Bata Men's Formal Derby Leather Shoes", "Fashion", "Bata", "8216114", "Classic cushioned formal shoes for office and daily wear.", 1499),
    ("Paragon Max Men's Comfort Walk Sandals", "Fashion", "Paragon", "PG-MAX-8801", "Durable everyday velcro strap sandals with anti-skid sole.", 549),
    ("Crocs Classic Unisex Clogs", "Fashion", "Crocs", "10001", "Lightweight Iconic Crocs Comfort water-friendly slip-on clogs.", 2995),
    ("Levi's Men's 511 Slim Fit Stretch Jeans", "Fashion", "Levi's", "18298", "Classic slim-fit mid-rise stretch denim jeans.", 2199),
    ("Pepe Jeans Men's Regular Fit Denim Jeans", "Fashion", "Pepe Jeans", "PM207512", "Comfortable cotton-elastane everyday blue jeans.", 1899),
    ("Allen Solly Men's Slim Fit Cotton Shirt", "Fashion", "Allen Solly", "ASSF-SL-55", "100% cotton solid workwear shirt with buttoned cuffs.", 1599),
    ("Peter England Men's Formal Regular Shirt", "Fashion", "Peter England", "PESF-312", "Crisp cotton-blend office formal shirt with patch pocket.", 1099),
    ("US Polo Assn. Men's Cotton Polo T-Shirt", "Fashion", "U.S. Polo Assn.", "USPA-POLO-01", "Breathable pique knit collar polo tee with embroidered logo.", 1199),
    ("Jockey Men's Super Combed Cotton T-Shirt", "Fashion", "Jockey", "2714", "Soft 100% combed cotton crew neck everyday tee.", 599),
    ("Manyavar Men's Cotton Kurta Pyjama Set", "Fashion", "Manyavar", "MNY-KP-112", "Breathable woven cotton festive straight kurta with pyjama.", 2499),
    ("Fabindia Women's Cotton Kurta Palazzo Set", "Fashion", "Fabindia", "FAB-KP-308", "Handblock-inspired cotton kurta paired with flared palazzo.", 2799),
    ("Biba Women's Printed Cotton Anarkali Kurta", "Fashion", "Biba", "BIBA-ANR-24", "Flowy everyday ethnic cotton kurta with three-quarter sleeves.", 1799),
    ("W for Woman Straight Printed Cotton Kurta", "Fashion", "W for Woman", "W-STR-402", "Contemporary round-neck printed office-wear kurta.", 1399),
    ("Mysore Silk Saree (KSIC Traditional Zari Border)", "Fashion", "KSIC Mysore Silk", "KSIC-MS-101", "Authentic pure mulberry silk saree with rich gold zari pallu.", 18500),
    ("Ilkal Handloom Cotton Silk Saree", "Fashion", "Karnataka Handloom", "ILK-CS-204", "Traditional North Karnataka Ilkal saree with tope teni pallu.", 2899),
    ("Ramraj Pure Cotton White Double Dhoti", "Fashion", "Ramraj Cotton", "RC-DH-4M", "Soft combed 100% cotton festive double dhoti with gold border.", 799),
    ("Bata Women's Comfit Everyday Block Heels", "Fashion", "Bata", "6616322", "Soft padded insole slip-on heels designed for all-day comfort.", 1199),
    ("Lavie Women's Horse Tote Handbag", "Fashion", "Lavie", "LV-HORSE-TT", "Faux-leather roomy everyday shoulder tote with zip closure.", 1699),
    ("American Tourister Fizz Sch Backpack (32L)", "Fashion", "American Tourister", "AT-FIZZ-32", "3-compartment casual & college backpack with side bottle pocket.", 1399),
    ("Wildcraft Wiki 44L Casual Laptop Backpack", "Fashion", "Wildcraft", "WC-WIKI-44", "Water-resistant everyday backpack with padded laptop sleeve.", 1499),
    ("Skybags Brat 22L Casual Daypack", "Fashion", "Skybags", "SB-BRAT-22", "Lightweight printed school and travel daypack.", 749),
    ("Fastrack Analog Dial Men's Watch", "Fashion", "Fastrack", "3286SL01", "Minimalist quartz watch with stainless case and leather strap.", 2195),
    ("Titan Neo Analog Men's Formal Watch", "Fashion", "Titan", "1805QM04", "Water-resistant stainless steel strap classic dress watch.", 4495),
    ("Casio Vintage Digital Watch (A158WA-1DF)", "Fashion", "Casio", "A158WA-1DF", "Iconic stainless steel retro digital watch with LED backlight.", 1695),
    ("Ray-Ban Aviator Classic Sunglasses (RB3025)", "Fashion", "Ray-Ban", "RB3025", "Metal frame G-15 green lenses with 100% UV protection.", 6590),
    ("Puma Unisex Smashic Casual Sneakers", "Fashion", "Puma", "394371", "Clean court-inspired synthetic leather everyday white sneakers.", 2299),
    ("Reebok Men's Energy Runner LP Running Shoes", "Fashion", "Reebok", "REE-ER-LP", "Lightweight breathable mesh running & gym trainers.", 1999),
    ("ASICS Men's Gel-Contend 4B+ Running Shoes", "Fashion", "ASICS", "1011B334", "Rearfoot GEL technology cushioning with OrthoLite sockliner.", 2999),
    ("Campus Men's First Running Shoes", "Fashion", "Campus", "CG-352", "Memory foam insole lightweight budget sports shoes.", 1299),
    ("Red Tape Men's Classic White Casual Sneakers", "Fashion", "Red Tape", "RSO2740", "Cushioned PU sole low-top lifestyle sneakers.", 1599),
    ("Sparx Men's SS-453 Sports Sandals", "Fashion", "Sparx", "SS-453", "Washable velcro outdoor floater sandals with rugged outsole.", 799),
    ("Wrangler Men's Skanders Slim Tapered Jeans", "Fashion", "Wrangler", "W26259", "Comfort-stretch cotton denim jeans with five-pocket styling.", 1999),
    ("Van Heusen Men's Regular Fit Formal Trousers", "Fashion", "Van Heusen", "VHTF-REG", "Wrinkle-resistant poly-viscose flat-front office trousers.", 1699),
    ("Louis Philippe Men's Pure Cotton Formal Shirt", "Fashion", "Louis Philippe", "LP-FORM-01", "Fine twills long-sleeve crisp formal dress shirt.", 2199),
    ("Marks & Spencer Pure Cotton Checked Shirt", "Fashion", "Marks & Spencer", "MS-CHK-09", "Breathable casual button-down cotton shirt.", 2499),
    ("H&M Relaxed Fit Cotton Sweatshirt", "Fashion", "H&M", "HM-SWT-01", "Soft brushed-inside cotton-blend crewneck pullover.", 1499),
    ("Decathlon Quechua NH100 Rain Jacket", "Fashion", "Quechua", "QCH-NH100", "Waterproof packable hooded windbreaker for monsoon travel.", 1199),
    ("Aurelia Women's Printed Straight Cotton Kurta", "Fashion", "Aurelia", "AUR-KUR-12", "Everyday breathable cotton kurta with subtle ethnic motifs.", 999),
    ("Libas Women's Cotton Floral Kurta Set with Dupatta", "Fashion", "Libas", "LIB-SET-44", "3-piece straight kurta, trouser, and chiffon dupatta set.", 1899),
    ("Kanjivaram Pure Art Silk Festive Saree", "Fashion", "Nalli", "NAL-KJ-201", "Traditional temple-border woven silk saree with unstitched blouse.", 4499),
    ("Baggit Women's Classic Structured Sling Bag", "Fashion", "Baggit", "BAG-SL-19", "Cruelty-free textured synthetic leather crossbody sling bag.", 1299),
    ("Tommy Hilfiger Men's Genuine Leather Wallet", "Fashion", "Tommy Hilfiger", "TH-WLT-31", "RFID-safe bifold smooth leather wallet with 6 card slots.", 1899),
    ("Titan Raga Viva Analog Women's Watch", "Fashion", "Titan", "2606WM08", "Rose-gold dial bracelet dress watch with 30m water resistance.", 4995),
    ("Fossil Gen 6 Analog Stainless Men's Watch", "Fashion", "Fossil", "FS5304", "Minimalist chronograph quartz watch with brown leather strap.", 7995),
    ("Safari Pentagon Hardside Cabin Trolley Bag (55cm)", "Fashion", "Safari", "SF-PENT-55", "Scratch-resistant polypropylene 4-wheel cabin luggage with TSA lock.", 2499),

    # --- Beauty: 50 ---
    ("Minimalist 10% Niacinamide Face Serum (30ml)", "Beauty", "Minimalist", "MIN-NIA-30", "With Zinc & Matmarine to reduce blemishes, oiliness, and pores.", 569),
    ("Minimalist 2% Salicylic Acid Face Wash (100ml)", "Beauty", "Minimalist", "MIN-SAL-100", "Sulfate-free daily cleanser for acne-prone and oily skin.", 284),
    ("Minimalist SPF 50 PA++++ Multi-Vitamin Sunscreen", "Beauty", "Minimalist", "MIN-SPF50-50", "No white cast broad-spectrum lightweight sunscreen (50g).", 379),
    ("The Derma Co 1% Hyaluronic Sunscreen Aqua Gel", "Beauty", "The Derma Co", "TDC-HYA-50", "Fragrance-free SPF 50 PA++++ non-greasy gel sunscreen (50g).", 449),
    ("Cetaphil Gentle Skin Cleanser (250ml)", "Beauty", "Cetaphil", "CET-GSC-250", "Hydrating soap-free facial wash for dry to normal sensitive skin.", 599),
    ("Neutrogena Hydro Boost Water Gel (50g)", "Beauty", "Neutrogena", "NEU-HB-50", "Hyaluronic acid oil-free moisturizer for 48-hour hydration.", 990),
    ("Dot & Key Vitamin C + E Super Bright Moisturizer", "Beauty", "Dot & Key", "DK-VITC-60", "Sorbet-light brightening face cream with Sicilian blood orange.", 445),
    ("Plum 15% Vitamin C Face Serum (30ml)", "Beauty", "Plum", "PLM-VC-30", "With Mandarin and Kakadu Plum for glowing even skin tone.", 599),
    ("Garnier Micellar Cleansing Water (400ml)", "Beauty", "Garnier", "GAR-MIC-400", "All-in-1 gentle makeup remover and facial cleanser.", 349),
    ("Nivea Soft Light Moisturizer Cream (300ml)", "Beauty", "Nivea", "NIV-SFT-300", "Quick-absorbing daily moisturizing cream with Vitamin E & jojoba oil.", 399),
    ("Nivea Body Lotion Nourishing Body Milk (400ml)", "Beauty", "Nivea", "NIV-BM-400", "Deep moisture serum & almond oil lotion for very dry skin.", 395),
    ("Vaseline Intensive Care Deep Moisture Lotion (400ml)", "Beauty", "Vaseline", "VAS-DM-400", "Pure oat extract and micro-droplets of Vaseline jelly.", 365),
    ("Lakme Absolute Blur Perfect Makeup Primer (30g)", "Beauty", "Lakme", "LAK-PRM-30", "Silky matte primer that blurs pores for smooth makeup.", 650),
    ("Lakme 9 to 5 Primer + Matte Lipstick", "Beauty", "Lakme", "LAK-925-LIP", "Long-wear matte finish lip color with built-in primer.", 475),
    ("Maybelline New York Fit Me Matte+Poreless Foundation", "Beauty", "Maybelline", "MAY-FIT-30", "Natural matte liquid foundation with SPF 22 (30ml).", 499),
    ("Maybelline Lash Sensational Sky High Mascara", "Beauty", "Maybelline", "MAY-SKY-01", "Bamboo extract & fiber lengthening washable mascara.", 649),
    ("L'Oreal Paris Extraordinary Oil Hair Serum (100ml)", "Beauty", "L'Oreal Paris", "LOR-EXT-100", "6 rare flower oils for frizz control and heat protection.", 549),
    ("L'Oreal Paris Hyaluron Moisture 72H Shampoo (340ml)", "Beauty", "L'Oreal Paris", "LOR-HYA-340", "Hyaluronic acid plumping shampoo for dry, dehydrated hair.", 349),
    ("Mamaearth Onion Hair Fall Control Shampoo (400ml)", "Beauty", "Mamaearth", "ME-ON-400", "Sulfate-free shampoo with onion seed oil and plant keratin.", 499),
    ("Indulekha Bringha Hair Oil (100ml)", "Beauty", "Indulekha", "IND-OIL-100", "Ayurvedic proprietary medicine hair oil with selfie comb bottle.", 389),
    ("Parachute Advansed Gold Coconut Hair Oil (400ml)", "Beauty", "Parachute", "PAR-GLD-400", "Pure coconut oil enriched with Vitamin E for strong hair.", 225),
    ("Himalaya Purifying Neem Face Wash (200ml)", "Beauty", "Himalaya", "HIM-NFW-200", "Soap-free herbal formulation with neem and turmeric.", 245),
    ("Biotique Bio Papaya Tan Removal Scrub (100g)", "Beauty", "Biotique", "BIO-PAP-100", "Ayurvedic exfoliating face scrub for smooth glowing skin.", 165),
    ("Forest Essentials Delicate Facial Cleanser Kashmiri Saffron", "Beauty", "Forest Essentials", "FE-SAF-200", "Ayurvedic sulfate-free cleanser with saffron and neem (200ml).", 1495),
    ("Kama Ayurveda Pure Rosewater Toner (200ml)", "Beauty", "Kama Ayurveda", "KAMA-RW-200", "100% natural Kannauj steam-distilled rose hydrosol mist.", 1495),
    ("Mysore Sandal Gold Soap (125g Pack of 3)", "Beauty", "Mysore Sandal", "KSDL-GOLD-3", "Enriched with pure natural sandalwood oil and moisturizers.", 420),
    ("Mysore Sandal Classic Soap (150g Pack of 4)", "Beauty", "Mysore Sandal", "KSDL-CL-4", "Traditional Karnataka sandalwood oil bathing bar combo.", 360),
    ("Dabur Gulabari Premium Rose Water (250ml)", "Beauty", "Dabur", "DAB-GRW-250", "Natural skin toner and cleanser made with rose extracts.", 95),
    ("Vicco Turmeric Skin Cream (70g)", "Beauty", "Vicco", "VIC-TC-70", "Ayurvedic turmeric and sandalwood oil daily skincare cream.", 235),
    ("Philips Satinelle Essential Epilator (BRE235/00)", "Beauty", "Philips", "BRE235/00", "Gentle tweezing discs hair removal epilator with washable head.", 2499),
    ("Minimalist 5% Marula Oil Face Moisturizer (50g)", "Beauty", "Minimalist", "MIN-MAR-50", "Deeply hydrating Vitamin F & E cream for dry and normal skin.", 299),
    ("Simple Kind to Skin Refreshing Facial Wash (150ml)", "Beauty", "Simple", "SMP-FW-150", "100% soap-free gentle gel cleanser with Vitamin B5 & E.", 349),
    ("Bioderma Sensibio H2O Micellar Water (250ml)", "Beauty", "Bioderma", "BIO-SH2O-250", "Dermatological soothing makeup remover for sensitive skin.", 790),
    ("CeraVe Hydrating Cleanser for Normal to Dry Skin (236ml)", "Beauty", "CeraVe", "CRV-HC-236", "3 essential ceramides & hyaluronic acid non-foaming face wash.", 1050),
    ("COSRX Advanced Snail 96 Mucin Power Essence (100ml)", "Beauty", "COSRX", "CRX-SNL-100", "Lightweight repairing & hydrating essence for glass-skin glow.", 1190),
    ("La Roche-Posay Anthelios Invisible Fluid SPF 50+", "Beauty", "La Roche-Posay", "LRP-ANT-50", "Ultra-light broad-spectrum UV protection sunscreen (50ml).", 1750),
    ("Aqualogica Glow+ Dewy Sunscreen SPF 50+ PA++++", "Beauty", "Aqualogica", "AQL-GLW-50", "Papaya & Vitamin C hydrating no-white-cast sunscreen (50g).", 399),
    ("Dot & Key Barrier Repair Hydrating Face Wash", "Beauty", "Dot & Key", "DK-BR-100", "Ceramides & probiotic gentle cream cleanser (100ml).", 249),
    ("Pond's Super Light Gel Oil-Free Moisturizer (200g)", "Beauty", "Pond's", "PND-SLG-200", "Hyaluronic acid & Vitamin E non-sticky 24-hour hydration gel.", 365),
    ("Nivea Lip Balm Original Care (4.8g Pack of 2)", "Beauty", "Nivea", "NIV-LB-2", "24-hour moisture with shea butter and natural oils.", 260),
    ("Vaseline Lip Therapy Rosy Lips Tin (17g)", "Beauty", "Vaseline", "VAS-RL-17", "Soft rose-tinted petroleum jelly balm for dry chapped lips.", 220),
    ("Sugar Cosmetics Matte Attack Transferproof Lipstick", "Beauty", "SUGAR", "SUG-MAT-01", "Jojoba oil enriched ultra-matte long-wear lipstick.", 699),
    ("Nykaa So Matte! Creamy Matte Lipstick", "Beauty", "Nykaa", "NYK-MAT-12", "Intense single-stroke pigment comfortable matte lip color.", 425),
    ("Swiss Beauty Liquid Concealer (6g)", "Beauty", "Swiss Beauty", "SB-CON-06", "Full-coverage crease-resistant blendable under-eye concealer.", 229),
    ("Dove Intense Repair Shampoo (650ml)", "Beauty", "Dove", "DOV-IR-650", "Keratin repair actives nourish damaged dry hair.", 495),
    ("Tresemme Keratin Smooth Shampoo (580ml)", "Beauty", "TRESemme", "TRS-KS-580", "Argan oil & keratin frizz-control salon-smooth shampoo.", 499),
    ("Philips BT3231/15 Beard Trimmer (60 Min Runtime)", "Beauty", "Philips", "BT3231/15", "DuraPower technology self-sharpening titanium blades trimmer.", 1699),
    ("Gillette Mach3 Manual Shaving Razor + 4 Cartridges", "Beauty", "Gillette", "GIL-M3-4", "3 stronger-than-steel blades with lubrication strip.", 599),
    ("Nivea Men Fresh Active Roll-On Deodorant (50ml)", "Beauty", "Nivea", "NIV-RO-50", "48-hour ocean extract long-lasting freshness roll-on.", 199),
    ("Engage Yang Eau de Parfum for Women (100ml)", "Beauty", "Engage", "ENG-YNG-100", "Floral fruity long-lasting everyday fragrance spray.", 449),

    # --- Groceries: 50 ---
    ("Aashirvaad Shudh Chakki Whole Wheat Atta (10kg)", "Groceries", "Aashirvaad", "AAS-MP-10K", "100% MP Sharbati wheat flour for soft and fluffy rotis.", 495),
    ("Aashirvaad Select 100% MP Sharbati Atta (5kg)", "Groceries", "Aashirvaad", "AAS-SEL-5K", "Premium Sharbati wheat flour sealed for natural aroma.", 325),
    ("Fortune Sunlite Refined Sunflower Oil (5L Jar)", "Groceries", "Fortune", "FOR-SUN-5L", "Light refined sunflower oil fortified with Vitamins A and D.", 760),
    ("Saffola Gold Blended Edible Oil (5L Jar)", "Groceries", "Saffola", "SAF-GLD-5L", "Heart-healthy rice bran and corn oil blend with LOSORB tech.", 940),
    ("Fortune Rozana Basmati Rice (5kg)", "Groceries", "Fortune", "FOR-BAS-5K", "Everyday aged aromatic long-grain basmati rice.", 449),
    ("India Gate Classic Basmati Rice (5kg)", "Groceries", "India Gate", "IG-CLS-5K", "2-year aged extra-long slender basmati grains for biryani.", 949),
    ("Daawat Rozana Super Basmati Rice (5kg)", "Groceries", "Daawat", "DAW-RS-5K", "Fluffy everyday basmati rice suitable for pulao and jeera rice.", 430),
    ("Tata Sampann Unpolished Toor Dal (1kg)", "Groceries", "Tata Sampann", "TS-TD-1K", "High-protein unpolished arhar dal retaining natural nutrients.", 215),
    ("Tata Sampann Unpolished Moong Dal (1kg)", "Groceries", "Tata Sampann", "TS-MD-1K", "Naturally sweet split yellow moong dal without artificial polish.", 185),
    ("Tata Iodised Salt (1kg Pack of 2)", "Groceries", "Tata Salt", "TS-SALT-2K", "Vacuum-evaporated pure iodised cooking salt.", 56),
    ("Tata Tea Gold Leaf Tea (500g)", "Groceries", "Tata Tea", "TT-GOLD-500", "Assam CTC tea blended with 15% gently rolled long leaves.", 315),
    ("Taj Mahal Rich & Flavourful Tea (500g)", "Groceries", "Brooke Bond", "TAJ-500", "Signature Indian Assam tea blend known for aroma and strength.", 340),
    ("Bru Instant Coffee Powder (200g Pouch)", "Groceries", "Bru", "BRU-INS-200", "Rich South Indian roasted coffee-chicory blend.", 395),
    ("Nescafe Classic 100% Pure Instant Coffee (190g Jar)", "Groceries", "Nescafe", "NES-CLS-190", "Rich dark-roasted Robusta coffee beans instant powder.", 595),
    ("Amul Pure Cow Ghee (1L Tin)", "Groceries", "Amul", "AML-GHEE-1L", "Rich granular pure cow milk ghee from Anand.", 645),
    ("Patanjali Cow's Pure Desi Ghee (1L Jar)", "Groceries", "Patanjali", "PAT-CG-1L", "Traditional granular cow ghee for daily Indian cooking.", 650),
    ("Dabur Honey 100% Pure (1kg Jar)", "Groceries", "Dabur", "DAB-HNY-1K", "NMR-tested pure natural honey with zero added sugar.", 399),
    ("Quaker Rolled Oats (2kg Value Pack)", "Groceries", "Quaker", "QKR-OATS-2K", "100% wholegrain heart-healthy breakfast oats high in fiber.", 349),
    ("Kellogg's Corn Flakes Original (875g)", "Groceries", "Kellogg's", "KEL-CF-875", "Crispy golden breakfast cereal fortified with Iron and B vitamins.", 345),
    ("Kellogg's Muesli Fruit, Nut & Seeds (750g)", "Groceries", "Kellogg's", "KEL-MUS-750", "Multigrain breakfast cereal with almonds, raisins, and seeds.", 420),
    ("Pintola All Natural Peanut Butter Crunchy (1kg)", "Groceries", "Pintola", "PIN-PB-1K", "Unsweetened 100% roasted peanuts high-protein spread (30g protein).", 399),
    ("MTR Instant Rava Idli Mix (500g Pack of 2)", "Groceries", "MTR", "MTR-RI-1KG", "Authentic South Indian semolina idli mix with cashew and spices.", 270),
    ("Maggi 2-Minute Masala Noodles (12-Pack 840g)", "Groceries", "Maggi", "MAG-12P", "India's favorite masala instant noodles value pack.", 168),
    ("Kissan Fresh Tomato Ketchup (1.1kg Pouch)", "Groceries", "Kissan", "KIS-KET-11", "Made with 100% real tomatoes with easy spout pouch.", 135),
    ("Happilo 100% Natural Californian Almonds (500g)", "Groceries", "Happilo", "HAP-ALM-500", "Premium crunchy whole raw badam in resealable pack.", 499),
    ("Farmley Popular Whole Cashews W320 (500g)", "Groceries", "Farmley", "FRM-CAS-500", "Hygienically packed crunchy whole kaju nuts.", 549),
    ("Bournvita Health Drink Refill Pack (1kg)", "Groceries", "Cadbury", "BRN-1KG", "Malted chocolate nutrition drink with Vitamin D & calcium.", 415),
    ("Horlicks Classic Malt Refill Pack (1kg)", "Groceries", "Horlicks", "HOR-1KG", "Clinically proven nutrition drink supporting bone & muscle growth.", 425),
    ("Organic India Classic Tulsi Green Tea (25 Bags)", "Groceries", "Organic India", "OI-TGT-25", "Stress-relieving antioxidant blend of organic Tulsi and green tea.", 185),
    ("Everest Kashmiri Lal Chilli Powder (500g)", "Groceries", "Everest", "EVR-KASH-500", "Vibrant natural red chilli powder with mild heat.", 285),
    ("Aashirvaad Iodised Salt (1kg)", "Groceries", "Aashirvaad", "AAS-SLT-1K", "Solar-evaporated pure crystalline salt with balanced iodine.", 28),
    ("Fortune Kachi Ghani Pure Mustard Oil (1L Bottle)", "Groceries", "Fortune", "FOR-MST-1L", "Cold-pressed pungent mustard oil rich in Omega-3.", 175),
    ("Dhara Filtered Groundnut Oil (1L Pouch)", "Groceries", "Dhara", "DHR-GN-1L", "Traditional nutty-aroma groundnut cooking oil.", 210),
    ("Borges Extra Virgin Olive Oil (1L Bottle)", "Groceries", "Borges", "BRG-EVOO-1L", "First cold-pressed Mediterranean olive oil for salads and cooking.", 1399),
    ("Tata Sampann Unpolished Chana Dal (1kg)", "Groceries", "Tata Sampann", "TS-CD-1K", "Protein-rich unpolished Bengal gram split dal.", 145),
    ("Tata Sampann Kabuli Chana (1kg)", "Groceries", "Tata Sampann", "TS-KC-1K", "Bold unpolished chickpeas for chole and salads.", 225),
    ("24 Mantra Organic Tur Dal (1kg)", "Groceries", "24 Mantra", "24M-TD-1K", "Certified organic pesticide-free unpolished pigeon peas.", 245),
    ("India Gate Feast Rozzana Basmati Rice (5kg)", "Groceries", "India Gate", "IG-FR-5K", "Value everyday long-grain aromatic basmati rice.", 420),
    ("Red Label Natural Care Tea (500g)", "Groceries", "Brooke Bond", "RL-NC-500", "Assam tea infused with 5 Ayurvedic herbs (tulsi, ginger, cardamom).", 295),
    ("Wagh Bakri Premium Leaf Tea (500g)", "Groceries", "Wagh Bakri", "WB-PRM-500", "Strong brisk-liquor Indian Assam black tea blend.", 285),
    ("Davidoff Rich Aroma Instant Coffee (100g Jar)", "Groceries", "Davidoff", "DAV-RA-100", "100% Arabica freeze-dried intense aromatic coffee.", 549),
    ("Continental Xtra Instant Coffee (200g Jar)", "Groceries", "Continental", "CNT-XTR-200", "70% coffee 30% chicory chunky granules instant blend.", 365),
    ("Saffola Masala Oats Classic Masala (500g)", "Groceries", "Saffola", "SAF-MO-500", "Wholesome multigrain savory Indian spiced oats.", 195),
    ("Bagrry's Crunchy Muesli No Added Sugar (750g)", "Groceries", "Bagrry's", "BAG-MUS-750", "High-fiber multigrain breakfast with almonds and raisins.", 399),
    ("Nutella Hazelnut Spread with Cocoa (350g Jar)", "Groceries", "Ferrero", "NUT-350", "Creamy roasted hazelnut chocolate spread for toast & pancakes.", 395),
    ("Amul Butter Pasteurised (500g Pack)", "Groceries", "Amul", "AML-BTR-500", "Classic salted creamy table butter.", 285),
    ("Amul Taaza Toned Milk (1L Tetra Pack, Pack of 2)", "Groceries", "Amul", "AML-TZ-2L", "UHT-treated long-life toned milk needing no boiling.", 148),
    ("MDH Deggi Mirch Chilli Powder (500g)", "Groceries", "MDH", "MDH-DEG-500", "Mildly spicy bright red Kashmiri-blend spice.", 395),
    ("Everest Garam Masala (100g Box)", "Groceries", "Everest", "EVR-GM-100", "Aromatic blend of 14 traditional Indian whole spices.", 92),
    ("Haldiram's Aloo Bhujia (1kg Family Pack)", "Groceries", "Haldiram's", "HLD-AB-1K", "Crispy spiced potato and gram flour traditional namkeen.", 235),

    # --- Home: 50 ---
    ("Wakefit Orthopedic Memory Foam Queen Mattress (6-Inch)", "Home", "Wakefit", "WKF-ORTHO-6Q", "78x60x6 inch medium-firm supportive memory foam mattress.", 11999),
    ("Wakefit Reversible Microfiber Double Comforter", "Home", "Wakefit", "WKF-CMF-200", "Lightweight 200 GSM all-season breathable AC duvet.", 1499),
    ("Wakefit Hollow Fiber Sleeping Pillows (Set of 2)", "Home", "Wakefit", "WKF-PIL-2", "Soft breathable hotel-style microfiber sleeping pillows.", 699),
    ("SleepyCat Original Orthopedic Queen Mattress (6-Inch)", "Home", "SleepyCat", "SC-ORTHO-6Q", "Gel memory foam mattress with removable breathable zipper cover.", 12999),
    ("Solimo 144 TC Cotton Double Bedsheet with 2 Pillow Covers", "Home", "Amazon Brand - Solimo", "SOL-BS-144", "100% soft breathable cotton printed double bedsheet.", 649),
    ("Jaipur Block Print Cotton King Bedsheet", "Home", "Fabindia", "FAB-BS-K1", "100% cotton double king-size bedsheet with 2 pillow covers.", 1699),
    ("Bombay Dyeing 100% Cotton Double Bedsheet", "Home", "Bombay Dyeing", "BD-BS-DBL", "Colorfast soft woven cotton bedsheet with matching pillow covers.", 1099),
    ("Spaces Atrium 100% Cotton Bath Towel (Set of 2)", "Home", "Spaces", "SPC-TWL-2", "500 GSM ultra-absorbent quick-dry cotton bath towels.", 899),
    ("Cello Novelty Plastic Multipurpose Cabinet", "Home", "Cello", "CEL-CAB-04", "Easy-assemble sturdy plastic home storage organizer with 4 shelves.", 2499),
    ("Nilkamal Freedom Mini Medium Plastic Storage Cabinet", "Home", "Nilkamal", "NIL-FMM-01", "Weatherproof lightweight cupboard for home, study, or balcony.", 3990),
    ("Green Soul Jupiter Superb Ergonomic Office Chair", "Home", "Green Soul", "GS-JUP-01", "Breathable mesh high-back office chair with adjustable lumbar & tilt.", 8990),
    ("Sleep Company Onyx Orthopedic Office Chair", "Home", "The Sleep Company", "TSC-ONYX", "Patented SmartGRID seat technology ergonomic work-from-home chair.", 14999),
    ("Solimo Engineered Wood Study Desk (Walnut)", "Home", "Amazon Brand - Solimo", "SOL-DSK-WL", "Compact home office computer table with open side storage shelves.", 3999),
    ("Wipro Garnet 9W Smart LED Bulb (Pack of 2)", "Home", "Wipro", "WIP-GAR-2", "16 million colors Wi-Fi smart bulb compatible with Alexa & Google.", 999),
    ("Philips Ace Saver 20W LED Batten Tubelight (Pack of 2)", "Home", "Philips", "PHL-BAT-20W", "4-foot 6500K cool daylight surge-protected LED batten.", 449),
    ("Story@Home Blackout Room Darkening Curtains (Set of 2, 7ft)", "Home", "Story@Home", "SH-CRT-7FT", "Triple-weave thermal insulated eyelet door curtains.", 899),
    ("Status Contract Anti-Skid Floor Runner Mat", "Home", "Status", "STS-RNR-1", "Machine-washable microfiber bedside & hallway carpet runner.", 499),
    ("Scotch-Brite Spin Mop with Twin Bucket & 2 Refills", "Home", "Scotch-Brite", "SB-MOP-TWIN", "360-degree telescopic handle microfiber floor cleaning mop.", 1299),
    ("Gala e-Quick Spin Mop with Easy Wheels", "Home", "Gala", "GAL-SPIN-01", "Stainless steel wringer bucket with microfiber mop head.", 1449),
    ("Bathla Mobilift 4-Step Aluminium Folding Ladder", "Home", "Bathla", "BTH-LAD-4", "Anti-skid wide steps lightweight rust-proof home step ladder.", 2999),
    ("Bathla Mobidry Neo Steel Cloth Drying Stand", "Home", "Bathla", "BTH-DRY-NEO", "Foldable corrosion-resistant indoor/balcony laundry rack.", 2399),
    ("Vinod Steel Stainless Dinner Set (24 Pieces)", "Home", "Vinod Steel", "VND-DS-24", "Mirror-finish food-grade stainless steel thali, katori, and spoon set.", 2199),
    ("Neelam Heavy Gauge Steel Storage Dabba Set (5 Pcs)", "Home", "Neelam Steel", "NLM-DB-5", "Stackable airtight stainless steel kitchen & pantry canisters.", 999),
    ("Channapatna Wooden Lacquerware Toy Train Set", "Home", "Channapatna Crafts", "CHP-TRN-01", "GI-tagged handcrafted natural vegetable-dye wooden toy train.", 699),
    ("Channapatna Wooden Kitchen Play Set (12 Pcs)", "Home", "Channapatna Crafts", "CHP-KIT-12", "Eco-friendly traditional Karnataka artisan lacquered wooden toys.", 849),
    ("CraftVatika Brass Akhand Diya with Glass Chimney", "Home", "CraftVatika", "CV-DIY-02", "Pure brass pooja oil lamp with borosilicate wind-guard cover.", 449),
    ("Ajanta Abstract Silent Sweep Wall Clock (12-Inch)", "Home", "Ajanta", "AJN-CLK-12", "Non-ticking step-less quartz wall clock for bedroom & living room.", 499),
    ("GM Modular 4-Socket Extension Board with Surge Protector", "Home", "GM", "GM-3060", "2-meter heavy-duty cord, master switch, and safety shutters.", 475),
    ("Godrej aer Matic Automatic Room Freshener Kit", "Home", "Godrej aer", "GOD-AER-KIT", "Battery-operated spray dispenser with Violet Valley Bloom refill.", 449),
    ("Odonil Room Air Freshening Spray & Gel Combo", "Home", "Odonil", "ODN-COM-4", "Long-lasting floral & citrus fragrance blocks for home and bath.", 299),
    ("Duroflex LiveIn Orthopedic Memory Foam Mattress (6-Inch Queen)", "Home", "Duroflex", "DUR-LV-6Q", "Triple-layered anti-microbial memory foam mattress in a box.", 12499),
    ("Wakefit ShapeSense Orthopedic Classic Pillows (Set of 2)", "Home", "Wakefit", "WKF-MEM-P2", "CertiPUR-US certified contouring memory foam neck pillows.", 1699),
    ("Sleepyhead Original 3-Layered BodyIQ Queen Mattress", "Home", "Sleepyhead", "SH-IQ-6Q", "Orthopedic memory foam mattress with breathable outer cover.", 11499),
    ("Trident 144 TC Cotton Floral Double Bedsheet", "Home", "Trident", "TRI-BS-144", "Soft skin-friendly pure cotton double sheet with 2 pillowcases.", 749),
    ("Urban Space 100% Cotton Blackout Door Curtains (Set of 2)", "Home", "Urban Space", "US-CRT-7FT", "Heavy-weave natural cotton curtains for bedroom and living room.", 1399),
    ("Nilkamal Novella Plastic Dining Chairs (Set of 4)", "Home", "Nilkamal", "NIL-NOV-4", "Weatherproof matte-finish stackable indoor/outdoor chairs.", 4499),
    ("Featherlite Liberate High Back Mesh Office Chair", "Home", "Featherlite", "FL-LIB-HB", "Self-calibrating multi-lock synchro mechanism ergonomic chair.", 14990),
    ("Cellbell Desire C104 Mesh Mid Back Office Chair", "Home", "Cellbell", "CB-C104", "Heavy-duty metal base breathable mesh study & WFH chair.", 4299),
    ("IKEA LACK Side Table (55x55cm Black-Brown)", "Home", "IKEA", "IKE-LCK-55", "Minimalist lightweight honeycomb-core coffee/bedside table.", 999),
    ("Philips Hue White & Color Ambiance 9.5W Smart Bulb", "Home", "Philips", "PHL-HUE-9W", "Bluetooth & Zigbee 16M color smart LED bulb.", 2999),
    ("Syska 12W LED Bulb (Pack of 4, Cool Day Light)", "Home", "Syska", "SYS-12W-4", "1200-lumen energy-efficient B22 pin base LED bulbs.", 449),
    ("Esquire Elegant Spin Mop with Big Wheels", "Home", "Esquire", "ESQ-MOP-01", "Dual bucket microfiber spin mop with liquid soap dispenser.", 1199),
    ("Pigeon by Stovekraft Aluminium 5-Step Ladder", "Home", "Pigeon", "PIG-LAD-5", "Foldable corrosion-free platform step ladder for home use.", 3499),
    ("Cello Kleeno Dustbin with Swing Lid (15L)", "Home", "Cello", "CEL-BIN-15", "Compact hygienic indoor plastic waste bin for kitchen & study.", 349),
    ("Milton Spotzero Classic Pocha Floor Wiper", "Home", "Spotzero", "SZ-WPR-01", "Extra-wide EVA foam blade telescopic floor wiper.", 299),
    ("All Out Ultra Mosquito Repellent Machine + 2 Refills", "Home", "All Out", "AO-ULT-2", "Dual-mode liquid vaporizer starter pack for mosquito protection.", 215),
    ("Good Knight Gold Flash Machine + 2 Refills", "Home", "Good Knight", "GK-GF-2", "Flash-vapour mosquito repellent combo pack.", 210),
    ("Dettol Antiseptic Liquid Disinfectant (1L Bottle)", "Home", "Dettol", "DET-LIQ-1L", "Multipurpose first-aid and household surface antiseptic.", 349),
    ("Lizol Disinfectant Surface & Floor Cleaner (2L Citrus)", "Home", "Lizol", "LIZ-CIT-2L", "Kills 99.9% germs across tiles, marble, and granite floors.", 365),
    ("Harpic Power Plus Toilet Cleaner (1L Pack of 2)", "Home", "Harpic", "HRP-PP-2L", "Thick stain-removing disinfectant toilet bowl cleaner.", 395),

    # --- Sports: 50 ---
    ("Nivia Storm Football (Size 5)", "Sports", "Nivia", "FB-288YL", "Moulded rubber football suitable for hard ground and grass.", 449),
    ("Nivia Shining Star Hand Stitched Football (Size 5)", "Sports", "Nivia", "FB-805", "32-panel PU stitched all-weather match and training football.", 899),
    ("Cosco Platina Football (Size 5)", "Sports", "Cosco", "FB-PLAT-5", "Soft-touch TPU leatherette hand-sewn soccer ball.", 799),
    ("Cosco Kashmir Willow Cricket Bat (Full Size)", "Sports", "Cosco", "CB-KW-SH", "Short-handle Kashmir willow bat with rubber grip.", 1199),
    ("MRF Genius Chase Master Kashmir Willow Cricket Bat", "Sports", "MRF", "MRF-GCM-SH", "Thick edges, curved blade full-size cricket bat with cover.", 1999),
    ("SG RSD Spark Kashmir Willow Cricket Bat", "Sports", "SG", "SG-RSD-SH", "Seasoned Kashmir willow short-handle bat for leather ball.", 2299),
    ("SS Master 500 English Willow Cricket Bat", "Sports", "SS", "SS-M500-SH", "Grade-4 English willow blade with Sarawak cane handle.", 6999),
    ("Cosco Championship Tennis Balls (Pack of 3)", "Sports", "Cosco", "TB-CH-3", "High-bounce pressurized felt balls for cricket and tennis.", 260),
    ("Yonex GR 303 Badminton Racket Set (2 Rackets)", "Sports", "Yonex", "GR-303-SET", "Aluminium frame badminton rackets with full cover.", 1149),
    ("Yonex Astrox Lite 27i Graphite Badminton Racket", "Sports", "Yonex", "AX-L27I", "77g ultra-light isometric head full graphite racket (30 lbs tension).", 1899),
    ("Li-Ning G-Force Superlite 3800 Carbon Badminton Racket", "Sports", "Li-Ning", "LN-GF3800", "79g high-tensile slim shaft carbon fiber racket with cover.", 1999),
    ("Yonex Mavis 350 Nylon Shuttlecock (Tube of 6)", "Sports", "Yonex", "MAVIS-350", "Tournament-grade medium-speed green cap nylon shuttles.", 1099),
    ("Stag 4-Star Table Tennis Racket & 3 Balls Set", "Sports", "Stag", "STG-TT-4S", "ITTF approved rubber paddle with balanced spin and speed.", 699),
    ("Strauss Anti-Skid EVA Yoga Mat (6mm)", "Sports", "Strauss", "YM-6MM-BL", "Cushioned workout and yoga mat with carry strap.", 599),
    ("Boldfit TPE Yoga Mat (6mm Anti-Slip)", "Sports", "Boldfit", "BF-TPE-6", "Eco-friendly dual-layer textured exercise mat for home workouts.", 799),
    ("Aurion PVC Hex Dumbbell Set (5kg x 2 = 10kg)", "Sports", "Aurion", "AUR-DB-10", "Anti-roll hexagonal home gym dumbbells with non-slip grip.", 749),
    ("Kore 20kg PVC Home Gym & Barbell Combo Set", "Sports", "Kore", "KORE-20KG", "Adjustable weight plates with curl rod, straight rod, and locks.", 1599),
    ("Cockatoo 20kg Rubberized Adjustable Dumbbell Set", "Sports", "Cockatoo", "CKT-20KG", "Durable weight plates with chrome rods for strength training.", 2499),
    ("Boldfit Heavy Resistance Pull-Up Band", "Sports", "Boldfit", "BF-RES-HV", "Natural latex loop band for pull-ups, stretching, and mobility.", 399),
    ("Nivia Ball Bearing Speed Skipping Rope", "Sports", "Nivia", "SR-668", "Adjustable tangle-free fitness jump rope with foam handles.", 220),
    ("Boldfit Adjustable Hand Grip Strengthener (10-60kg)", "Sports", "Boldfit", "BF-HG-60", "Spring resistance forearm & wrist exerciser with counter.", 249),
    ("Spalding NBA Street Phantom Basketball (Size 7)", "Sports", "Spalding", "SPL-74685", "Durable outdoor rubber sponge-carcass basketball.", 1199),
    ("Cosco Super Volley Leather Volleyball (Size 4)", "Sports", "Cosco", "VB-SV-4", "18-panel pasted volleyball with butyl bladder.", 649),
    ("Speedo Biofuse 2.0 Swimming Goggles", "Sports", "Speedo", "SPD-BF2", "Anti-fog UV-protected wide-vision pool swimming goggles.", 1599),
    ("Decathlon Nabaiji Silicone Swimming Cap", "Sports", "Nabaiji", "NAB-CAP-SIL", "Comfortable waterproof high-stretch silicone swim cap.", 399),
    ("Hercules Roadeo A50 26T Mountain Bicycle", "Sports", "Hercules", "ROD-A50-26", "Steel frame 21-speed disc-brake MTB bicycle.", 11990),
    ("Leader Scout MTB 26T Single Speed Bicycle", "Sports", "Leader", "LDR-SCT-26", "Rigid fork steel frame commuter cycle with front/rear reflectors.", 5299),
    ("Strauss Cyclone 21-Inch Skateboard", "Sports", "Strauss", "STR-SKB-21", "9-ply maple wood deck with PU wheels and ABEC bearings.", 1299),
    ("Nivia Encounter Football Studs Shoes", "Sports", "Nivia", "FB-ENC-01", "Lightweight PVC synthetic turf & ground football cleats.", 949),
    ("SG Ecolite Cricket Batting Gloves", "Sports", "SG", "SG-ECOL-BG", "Cotton palm with high-density foam finger protection.", 549),
    ("Nivia Carbonite 6.0 Football Studs", "Sports", "Nivia", "FB-CRB-6", "Moulded TPU soleplate lightweight turf & ground football boots.", 1099),
    ("Vector X Thunder Size 5 Moulded Football", "Sports", "Vector X", "VX-THN-5", "Water-resistant 32-panel rubberized outdoor practice football.", 429),
    ("SG Sierra 250 Kashmir Willow Cricket Bat", "Sports", "SG", "SG-SR250", "Full-size thick-edge Kashmir willow bat with toe guard.", 2799),
    ("DSC Intense Attitude Kashmir Willow Cricket Bat", "Sports", "DSC", "DSC-IA-SH", "Pronounced bow short-handle bat for balanced pick-up.", 1899),
    ("Vicky Hard Tennis Cricket Balls (Pack of 6)", "Sports", "Vicky", "VCK-HT-6", "High-bounce heavy tennis balls for street & turf cricket.", 449),
    ("Yonex Nanoray Light 18i Graphite Badminton Racket", "Sports", "Yonex", "NR-L18I", "77g head-light fast-swing full graphite racket (30 lbs).", 1949),
    ("Yonex Muscle Power 29 Light Badminton Racket", "Sports", "Yonex", "MP-29LT", "Isometric head frame with muscle power grommets for durability.", 2599),
    ("Li-Ning XP-2020 Aluminium Badminton Racket", "Sports", "Li-Ning", "LN-XP2020", "Beginner-friendly sturdy frame badminton racket with cover.", 699),
    ("Yonex Mavis 200i Nylon Shuttlecock (Tube of 6)", "Sports", "Yonex", "MAVIS-200I", "Durable practice nylon shuttlecocks for indoor & outdoor play.", 599),
    ("GKI Kung Fu DX Table Tennis Bat", "Sports", "GKI", "GKI-KF-DX", "ITTF approved offensive rubber TT paddle with zip cover.", 749),
    ("WiseLife Alignment TPE Yoga Mat (6mm)", "Sports", "WiseLife", "WL-TPE-6", "Body-alignment laser-engraved anti-slip eco-friendly yoga mat.", 1299),
    ("Cockatoo 10kg PVC Home Gym Dumbbell Set", "Sports", "Cockatoo", "CKT-10KG", "4x2.5kg plates with dual rods and spinlock collars.", 799),
    ("Kore 30kg PVC-DM Home Gym Fitness Kit", "Sports", "Kore", "KORE-30KG", "Complete barbell, dumbbell rods, and 30kg adjustable plates.", 2199),
    ("Strauss Skipping Rope with Foam Handles", "Sports", "Strauss", "STR-JR-01", "Lightweight PVC cord cardio jump rope for men and women.", 199),
    ("Boldfit Heavy Duty Push-Up Bar Stands (Pair)", "Sports", "Boldfit", "BF-PUB-01", "S-shaped non-slip foam-grip calisthenics push-up handles.", 349),
    ("Nivia Top Grip Size 7 Rubber Basketball", "Sports", "Nivia", "BB-492", "Deep pebble-grain outdoor concrete court basketball.", 599),
    ("Cosco Acclaim Size 4 Volleyball", "Sports", "Cosco", "VB-ACL-4", "Soft PU laminated hand-stitched indoor/outdoor volleyball.", 799),
    ("Speedo Rift Junior & Adult Swimming Goggles", "Sports", "Speedo", "SPD-RIFT", "Wide-vision hybrid frame anti-fog UV swim mask.", 1799),
    ("Lifelong FitPro LLTM09 Motorized Treadmill (2.5HP)", "Sports", "Lifelong", "LLTM09", "Foldable home running treadmill up to 12 km/h with LED display.", 16999),
    ("Reach AB-110 Air Bike Exercise Cycle", "Sports", "Reach", "AB-110", "Dual-action moving handles stationary cardio fitness cycle.", 6999),
]


def _ensure_tables(cursor):
    """Ensure all required tables exist without dropping verified data."""
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            brand TEXT NOT NULL,
            model TEXT NOT NULL,
            description TEXT NOT NULL,
            image_filename TEXT NOT NULL DEFAULT ''
        )
        """
    )
    cols = {row[1] for row in cursor.execute("PRAGMA table_info(products)").fetchall()}
    if "image_filename" not in cols:
        cursor.execute(
            "ALTER TABLE products ADD COLUMN image_filename TEXT NOT NULL DEFAULT ''"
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


def seed_real_catalog(db_path=DB_PATH):
    """Rebuild a clean catalog with verified real_products.csv + 325 real Indian products."""
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        _ensure_tables(cursor)

        # Remove old non-verified rows so re-running never leaves duplicates or stale items
        cursor.execute(
            """
            DELETE FROM price_history
            WHERE offer_id IN (
                SELECT offer_id FROM offers WHERE LOWER(data_status) != 'verified'
            )
            """
        )
        cursor.execute("DELETE FROM offers WHERE LOWER(data_status) != 'verified'")
        cursor.execute(
            "DELETE FROM products WHERE product_id NOT IN (SELECT DISTINCT product_id FROM offers)"
        )

        # Ensure all retailer stores exist
        for store_name, source_type in ALL_STORES:
            existing_store = cursor.execute(
                "SELECT store_id FROM stores WHERE LOWER(store_name) = LOWER(?)",
                (store_name,),
            ).fetchone()
            if existing_store is None:
                cursor.execute(
                    "INSERT INTO stores (store_name, source_type) VALUES (?, ?)",
                    (store_name, source_type),
                )
            else:
                cursor.execute(
                    "UPDATE stores SET source_type = ? WHERE store_id = ?",
                    (source_type, existing_store[0]),
                )

        conn.commit()
    finally:
        conn.close()

    # Re-sync direct-URL verified products from real_products.csv first
    import_real_products(db_path=db_path)

    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.cursor()
        store_id_by_name = {
            name: sid for sid, name in cursor.execute("SELECT store_id, store_name FROM stores")
        }

        now_utc = datetime.now(timezone.utc)
        now_iso = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")
        history_timestamps = [
            (now_utc - timedelta(days=3 * (9 - idx))).strftime("%Y-%m-%d %H:%M:%S UTC")
            for idx in range(10)
        ]

        added_products = 0
        skipped_products = 0
        added_offers = 0
        added_history = 0

        for prod_idx, (name, category, brand, model, description, base_price) in enumerate(REAL_CATALOG_PRODUCTS):
            existing = cursor.execute(
                "SELECT product_id FROM products WHERE LOWER(product_name) = LOWER(?)",
                (name,),
            ).fetchone()
            if existing is not None:
                skipped_products += 1
                continue

            image_filename = make_image_filename(name)
            cursor.execute(
                """
                INSERT INTO products (
                    product_name, category, brand, model, description, image_filename
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (name, category, brand, model, description, image_filename),
            )
            product_id = cursor.lastrowid
            added_products += 1

            matching_stores = CATEGORY_STORES[category]
            store_prices = _build_store_prices(base_price, prod_idx, len(matching_stores))

            for store_idx, (store_name, current_price) in enumerate(zip(matching_stores, store_prices)):
                store_id = store_id_by_name[store_name]
                search_url = _build_store_search_url(store_name, name)

                cursor.execute(
                    """
                    INSERT INTO offers (
                        product_id, store_id, price, currency, product_url, fetched_at, data_status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (product_id, store_id, current_price, "INR", search_url, now_iso, "demo"),
                )
                offer_id = cursor.lastrowid
                added_offers += 1

                history_prices = _build_history_series(current_price, prod_idx, store_idx)
                cursor.executemany(
                    """
                    INSERT INTO price_history (offer_id, recorded_price, recorded_at)
                    VALUES (?, ?, ?)
                    """,
                    [
                        (offer_id, rec_price, rec_at)
                        for rec_price, rec_at in zip(history_prices, history_timestamps)
                    ],
                )
                added_history += len(history_prices)

        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()

    print(
        f"Real catalog ready: added {added_products} products ({added_offers} store offers, "
        f"{added_history} history rows); kept {skipped_products} existing."
    )


if __name__ == "__main__":
    seed_real_catalog()
