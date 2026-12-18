"""
seed.py - Creates the SQLite database (pricewise.db) and inserts demo data.
Run this script once before starting the Flask app: py seed.py
"""

import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

# Store the database file in the same folder as this script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")


def create_tables(cursor):
    """Create the four PriceWise tables from scratch."""
    # Drop old tables first so re-running seed.py stays clean
    cursor.execute("DROP TABLE IF EXISTS price_history")
    cursor.execute("DROP TABLE IF EXISTS offers")
    cursor.execute("DROP TABLE IF EXISTS stores")
    cursor.execute("DROP TABLE IF EXISTS products")

    cursor.execute(
        """
        CREATE TABLE products (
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
        CREATE TABLE stores (
            store_id INTEGER PRIMARY KEY AUTOINCREMENT,
            store_name TEXT NOT NULL,
            source_type TEXT NOT NULL
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE offers (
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
        CREATE TABLE price_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id INTEGER NOT NULL,
            recorded_price REAL NOT NULL,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY (offer_id) REFERENCES offers(offer_id)
        )
        """
    )


def _round_price(raw_price):
    """Round demo INR prices neatly so they look realistic."""
    value = max(99, int(round(raw_price)))
    if value >= 10000:
        return int(round(value / 50.0) * 50)
    if value >= 1000:
        return int(round(value / 10.0) * 10)
    return int(round(value / 5.0) * 5)


def _build_store_prices(base_price, product_index, store_count):
    """Generate distinct slightly different prices across category stores."""
    # Small percentage spreads rotated by product_index so different stores win
    spreads = [-0.035, -0.015, 0.005, 0.022, 0.042]
    rotated = [spreads[(i + product_index) % len(spreads)] for i in range(store_count)]
    prices = []
    seen = set()
    for pct in rotated:
        candidate = _round_price(base_price * (1.0 + pct))
        while candidate in seen:
            candidate += 10 if base_price >= 1000 else 5
        seen.add(candidate)
        prices.append(candidate)
    return prices


# Category-to-store mapping using real Indian stores
CATEGORY_STORES = {
    "Mobiles": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Laptops": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Accessories": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Appliances": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Kitchen": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Fashion": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
    "Books": ["Amazon", "Flipkart"],
}


def _build_store_search_url(store_name, product_name):
    """Build each store's real search URL with URL-encoded product name."""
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
    return f"https://www.amazon.in/s?k={encoded}"


def _build_history_series(final_price, product_index, store_index):
    """Generate 10 realistic price points over the last 27 days ending at final_price."""
    # 10 multipliers: earlier 9 points vary slightly, 10th point matches current offer price
    patterns = [
        [1.06, 1.05, 1.07, 1.04, 1.03, 1.05, 1.02, 1.01, 1.02, 1.00],
        [1.04, 1.06, 1.05, 1.03, 1.04, 1.02, 1.03, 1.01, 0.99, 1.00],
        [1.08, 1.06, 1.05, 1.06, 1.04, 1.02, 1.01, 1.02, 1.01, 1.00],
        [1.03, 1.04, 1.02, 1.05, 1.03, 1.01, 1.02, 1.00, 1.01, 1.00],
    ]
    pattern = patterns[(product_index + store_index) % len(patterns)]
    series = []
    for step_idx, mult in enumerate(pattern):
        if step_idx == len(pattern) - 1:
            series.append(final_price)
        else:
            series.append(_round_price(final_price * mult))
    return series


# 84 demo products: 12 per category across all 7 PriceWise categories
# Tuple format: (product_name, category, brand, model, description, base_price_inr)
DEMO_PRODUCTS = [
    # --- Mobiles (12) ---
    ("NovaPhone 5G (128GB)", "Mobiles", "NovaTech", "NP-5G-128", "6.5-inch OLED display, 50MP dual camera, 5000mAh battery.", 24999),
    ("PixelLite S12 Smartphone", "Mobiles", "AuraMobile", "PL-S12", "Lightweight 5G phone with 8GB RAM and fast charging.", 19250),
    ("ZenCall Pro Max (256GB)", "Mobiles", "ZenCore", "ZC-PM256", "120Hz AMOLED screen with optical image stabilization.", 32499),
    ("VoltFone Edge 5G (128GB)", "Mobiles", "VoltGear", "VF-E5G", "Snap-ready triple camera setup with 67W turbo charge.", 21999),
    ("SkyWave M4 Lite", "Mobiles", "SkyWave", "SW-M4L", "6.6-inch FHD+ screen, 6GB RAM, dual stereo speakers.", 13999),
    ("OrionNote 14 Ultra", "Mobiles", "OrionTech", "ON-14U", "256GB UFS storage, flagship processor, titanium-style frame.", 54999),
    ("PulseOne Neo 5G", "Mobiles", "PulseMobile", "PO-N5G", "Slim 5G handset with 90Hz display and 5500mAh battery.", 16499),
    ("CrestView X8 Pro", "Mobiles", "CrestTel", "CV-X8P", "64MP portrait lens, glass back, and IP54 splash protection.", 28999),
    ("KiteMini Pocket 5G", "Mobiles", "KiteTech", "KM-P5G", "Compact 6.1-inch smartphone built for one-handed use.", 22499),
    ("Veloce Z9 Gaming Phone", "Mobiles", "Veloce", "VL-Z9G", "144Hz AMOLED panel with vapor chamber cooling.", 36999),
    ("AstraCore A22 Value", "Mobiles", "AstraMobile", "AC-A22", "Reliable everyday 4G/5G phone with clean UI and 128GB storage.", 11499),
    ("LumenFold Flip S1", "Mobiles", "LumenTech", "LF-FS1", "Compact foldable display with cover screen widgets.", 64999),

    # --- Laptops (12) ---
    ("AeroBook 14 Student Laptop", "Laptops", "AeroComp", "AB-14-I5", "14-inch FHD IPS laptop, 16GB RAM, 512GB NVMe SSD.", 48990),
    ("SwiftWork Pro 15.6 Laptop", "Laptops", "SwiftTech", "SW-15-R5", "Slim aluminum body with backlit keyboard and 10-hour battery.", 56500),
    ("NimbusAir 13 Ultrabook", "Laptops", "NimbusPC", "NA-13U", "1.1kg magnesium chassis with 16GB LPDDR5 RAM and Wi-Fi 6E.", 68990),
    ("ForgePlay G16 Gaming", "Laptops", "ForgeComp", "FP-G16", "16-inch 165Hz display, dedicated 6GB graphics, dual-fan cooling.", 79990),
    ("CampusBook E15 Essential", "Laptops", "CampusByte", "CB-E15", "15.6-inch anti-glare laptop, 8GB RAM, 512GB SSD for coursework.", 34990),
    ("ZenDesk Creator 14 OLED", "Laptops", "ZenCore", "ZD-C14O", "2.8K OLED color-accurate screen built for photo and video editing.", 84990),
    ("MetroBook Business 14", "Laptops", "MetroSys", "MB-B14", "Fingerprint reader, privacy webcam shutter, and USB-C PD charging.", 52490),
    ("Veloce Blade 15", "Laptops", "Veloce", "VB-15R7", "Octa-core processor with 1TB SSD and per-key RGB keyboard.", 91990),
    ("CloudNote Chrome-Style 14", "Laptops", "CloudPC", "CN-14S", "Fanless portable notebook with instant wake and 12-hour battery.", 26990),
    ("PixelFrame Studio 16", "Laptops", "PixelComp", "PF-S16", "16-inch 16:10 workstation display with 32GB RAM.", 104990),
    ("TrailBlazer Flip 2-in-1", "Laptops", "TrailTech", "TB-F360", "360-degree touchscreen convertible with included stylus.", 61990),
    ("CoreLite 15 Office Edition", "Laptops", "CoreLine", "CL-15OE", "Full numeric keypad, 16GB RAM, and gigabit Ethernet port.", 43990),

    # --- Accessories (12) ---
    ("SoundWave ANC Wireless Earbuds", "Accessories", "SoundWave", "SW-ANC-2", "Active noise cancellation with 30-hour charging case.", 2499),
    ("VoltCharge 65W GaN Adapter", "Accessories", "VoltGear", "VG-65W", "Compact dual USB-C fast charger for laptops and phones.", 1499),
    ("PulseBass Over-Ear Headphones", "Accessories", "PulseAudio", "PB-H400", "Bluetooth 5.3 headphones with 45-hour battery and soft earcups.", 3999),
    ("KeyCraft Mechanical 75% Keyboard", "Accessories", "KeyCraft", "KC-75M", "Hot-swappable tactile switches with white LED backlight.", 3499),
    ("GlidePro Wireless Ergonomic Mouse", "Accessories", "GlideTech", "GP-WM2", "Silent clicks, 4000 DPI sensor, and dual Bluetooth/2.4GHz mode.", 1299),
    ("PowerVault 20000mAh Bank", "Accessories", "VoltGear", "PV-20K", "22.5W PD fast-charging power bank with digital percentage display.", 1899),
    ("DockHub 7-in-1 USB-C Hub", "Accessories", "LinkBridge", "DH-7C", "4K HDMI, 100W pass-through charging, SD card reader, and 3x USB 3.0.", 2199),
    ("ChronoFit Smart Watch S3", "Accessories", "ChronoGear", "CF-S3", "1.43-inch AMOLED dial, SpO2 monitor, and 10-day battery life.", 4499),
    ("ArmorSleeve 15.6 Laptop Bag", "Accessories", "CarryCraft", "AS-156", "Water-resistant padded sleeve with front accessory organizer.", 1099),
    ("ClearCam 1080p Streaming Webcam", "Accessories", "ClearLens", "CC-1080", "Autofocus Full HD webcam with dual noise-reducing microphones.", 2799),
    ("StandPro Aluminum Laptop Riser", "Accessories", "DeskForge", "SP-AL1", "Foldable ventilated aluminum stand with 6 height angles.", 999),
    ("SnapPod Mag-Style Desk Stand", "Accessories", "AuraMobile", "SP-MAG", "Weighted phone stand with 360-degree tilt for video calls.", 799),

    # --- Appliances (12) ---
    ("CoolBreeze 1.5 Ton Inverter AC", "Appliances", "CoolBreeze", "CB-AC15", "5-star energy rated split AC with copper condenser.", 34990),
    ("PureSpin 7kg Front Load Washer", "Appliances", "PureHome", "PH-WM70", "1200 RPM inverter motor with quick wash and steam care.", 26990),
    ("FrostGuard 260L Double Door Fridge", "Appliances", "FrostGuard", "FG-260D", "Frost-free convertible refrigerator with digital inverter compressor.", 24990),
    ("ClearAir HEPA H13 Purifier", "Appliances", "PureHome", "CA-H13", "True HEPA filtration covering up to 450 sq ft with AQI ring.", 9499),
    ("QuickDry 6.5kg Semi-Auto Washer", "Appliances", "SpinMaster", "QD-65S", "Rust-proof body with high-speed spin tub and lint filter.", 11490),
    ("GlideSteam 1600W Garment Steamer", "Appliances", "CrestHome", "GS-1600", "25-second heat-up handheld and vertical fabric steamer.", 2999),
    ("CycloneVac Cordless Stick Vacuum", "Appliances", "CleanWave", "CV-S22", "22kPa suction power with motorized floor brush and HEPA filter.", 12990),
    ("SunRay 25L Storage Water Heater", "Appliances", "SunRay", "SR-25G", "Glass-lined tank with 2000W heating element and thermal cutoff.", 7890),
    ("BreezeTower 40-inch Tower Fan", "Appliances", "CoolBreeze", "BT-40T", "3-speed oscillation fan with sleep timer and remote control.", 4299),
    ("EcoWave 23L Solo Microwave", "Appliances", "EcoHome", "EW-23M", "Auto-cook menus, child lock, and easy-clean ceramic cavity.", 6490),
    ("MistFlow 4L Ultrasonic Humidifier", "Appliances", "PureHome", "MF-4L", "Whisper-quiet cool mist humidifier with 360-degree nozzle.", 2499),
    ("SmartView 43-inch 4K LED TV", "Appliances", "LumenTech", "SV-43UHD", "Bezel-less 4K HDR display with 24W Dolby-style stereo speakers.", 27990),

    # --- Books (12) ---
    ("Python Crash Course Guide", "Books", "TechPress", "ISBN-97801", "Beginner-friendly handbook covering Python fundamentals and projects.", 599),
    ("Clean Web Design Handbook", "Books", "PixelBooks", "ISBN-97802", "Practical guide to responsive layouts, typography, and UX.", 499),
    ("Data Structures in Practice", "Books", "AlgoPress", "ISBN-97803", "Illustrated walkthrough of trees, graphs, sorting, and complexity.", 649),
    ("SQL & Database Foundations", "Books", "TechPress", "ISBN-97804", "Step-by-step relational modeling, joins, indexing, and transactions.", 549),
    ("Modern Flask Web Apps", "Books", "CodeLeaf", "ISBN-97805", "Hands-on guide to Jinja templates, SQLite, and secure web routing.", 575),
    ("System Design Field Manual", "Books", "ArchBooks", "ISBN-97806", "Real-world architecture patterns for caching, queues, and scaling.", 799),
    ("Deep Focus Study Habits", "Books", "MindCraft", "ISBN-97807", "Actionable routines for students and engineers to beat distractions.", 349),
    ("Everyday Personal Finance", "Books", "RupeeWise", "ISBN-97808", "Simple guide to budgeting, emergency funds, and index investing.", 399),
    ("The Quiet Mountain Mystery", "Books", "HarborFiction", "ISBN-97809", "Atmospheric detective novel set in a misty Himalayan hill town.", 299),
    ("Starlight Over Meridian", "Books", "OrbitPress", "ISBN-97810", "Near-future sci-fi adventure about an orbital observatory crew.", 425),
    ("Essential Linux Command Line", "Books", "CodeLeaf", "ISBN-97811", "Concise shell scripting, permissions, and troubleshooting reference.", 520),
    ("World History in 50 Maps", "Books", "AtlasPrint", "ISBN-97812", "Illustrated visual journey across trade routes and civilizations.", 699),

    # --- Kitchen (12) ---
    ("BrewMaster Drip Coffee Maker", "Kitchen", "BrewMaster", "BM-CM600", "600ml programmable coffee maker with reusable mesh filter.", 2199),
    ("CrispAir 4.5L Digital Air Fryer", "Kitchen", "CrispAir", "CA-AF45", "Oil-free cooking with 8 preset modes and non-stick basket.", 4499),
    ("BlendMax 750W Mixer Grinder", "Kitchen", "BlendMax", "BM-750MG", "3 stainless steel jars with overload protector and copper motor.", 3299),
    ("SteamPot 5L Electric Pressure Cooker", "Kitchen", "ChefSpark", "SP-5L", "12 one-touch presets with inner stainless pot and keep-warm mode.", 5499),
    ("ToastCraft 2-Slice Pop-Up Toaster", "Kitchen", "ChefSpark", "TC-2S", "7 browning levels, reheat function, and removable crumb tray.", 1399),
    ("ThermoPour 1.5L Electric Kettle", "Kitchen", "BrewMaster", "TP-15K", "Double-wall cool-touch stainless steel kettle with auto shutoff.", 1199),
    ("IronChef 28cm Cast Iron Skillet", "Kitchen", "HearthCo", "IC-28CI", "Pre-seasoned heavy-duty pan suitable for gas and induction.", 1699),
    ("SlicePro 6-Piece Knife Block Set", "Kitchen", "BladeCraft", "SP-6KB", "High-carbon stainless kitchen knives in a pinewood countertop block.", 2499),
    ("InductCook 2000W Induction Stove", "Kitchen", "VoltHome", "IC-2000", "Feather-touch crystal glass panel with preset Indian cooking modes.", 2799),
    ("FreshSeal 12-Piece Glass Containers", "Kitchen", "PantryNeat", "FS-12GC", "Borosilicate meal-prep boxes with airtight silicone-lock lids.", 1899),
    ("WhiskPro 300W Hand Mixer", "Kitchen", "BakeJoy", "WP-300", "5-speed compact beater with dough hooks and stainless beaters.", 1499),
    ("AeroPress-Style Travel Brewer", "Kitchen", "BrewMaster", "TB-250", "Lightweight BPA-free manual coffee press for home and travel.", 1599),

    # --- Fashion (12) ---
    ("MetroStride Running Sneakers", "Fashion", "MetroFit", "MS-RUN-09", "Breathable knit upper with cushioned EVA sole for daily runs.", 1999),
    ("ClassicWeave Cotton Hoodie", "Fashion", "UrbanLoom", "CW-HD-M", "320 GSM combed cotton fleece hoodie with relaxed fit.", 1299),
    ("TrailTrek Waterproof Daypack", "Fashion", "TrailCraft", "TT-28L", "28L ergonomic backpack with padded laptop compartment and rain cover.", 1699),
    ("LinenBreeze Casual Shirt", "Fashion", "UrbanLoom", "LB-CS-L", "Breathable cotton-linen blend button-down shirt in regular fit.", 1149),
    ("FlexFit Stretch Chino Trousers", "Fashion", "MetroFit", "FF-CH-32", "Tapered stretch-cotton chinos with reinforced pocket stitching.", 1499),
    ("SunShield Polarized Sunglasses", "Fashion", "OptiVibe", "SS-UV400", "Lightweight matte frame with UV400 polarized anti-glare lenses.", 899),
    ("CloudWalk Memory Foam Loafers", "Fashion", "StrideWell", "CW-LF-08", "Slip-on everyday canvas loafers with cushioned arch insole.", 1599),
    ("NorthPeak Quilted Puffer Jacket", "Fashion", "AlpineWear", "NP-PJ-XL", "Wind-resistant lightweight winter jacket with zippered side pockets.", 2699),
    ("HeritageStitch Leather Belt", "Fashion", "CraftHide", "HS-LB-34", "Full-grain reversible dress belt with brushed metal buckle.", 799),
    ("ActiveDry Training T-Shirt", "Fashion", "MetroFit", "AD-TS-M", "Moisture-wicking athletic tee with flatlock seams.", 649),
    ("CanvasCraft Weekend Duffel Bag", "Fashion", "TrailCraft", "CC-40D", "40L rugged canvas cabin duffel with detachable shoulder strap.", 2199),
    ("MerinoSoft Winter Knit Beanie", "Fashion", "AlpineWear", "MS-BN-01", "Soft ribbed thermal beanie with fleece earband lining.", 499),
]


def seed_database():
    """Insert 7 Indian demo stores, 84 demo products, category-matched offers, and 10 history points per offer."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    create_tables(cursor)

    # 7 Indian e-commerce stores (all marked demo; search URLs point to real store search pages)
    stores = [
        ("Amazon", "demo"),
        ("Flipkart", "demo"),
        ("Myntra", "demo"),
        ("Ajio", "demo"),
        ("Croma", "demo"),
        ("Reliance Digital", "demo"),
        ("Tata CLiQ", "demo"),
    ]
    cursor.executemany(
        "INSERT INTO stores (store_name, source_type) VALUES (?, ?)",
        stores,
    )

    cursor.execute("SELECT store_id, store_name FROM stores ORDER BY store_id")
    store_id_by_name = {name: sid for sid, name in cursor.fetchall()}

    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

    # 10 timestamps spanning the last 27 days (3-day intervals ending now)
    history_timestamps = [
        (now_utc - timedelta(days=3 * (9 - idx))).strftime("%Y-%m-%d %H:%M:%S UTC")
        for idx in range(10)
    ]

    total_offers = 0
    total_history = 0

    for prod_idx, (name, category, brand, model, description, base_price) in enumerate(DEMO_PRODUCTS):
        cursor.execute(
            """
            INSERT INTO products (product_name, category, brand, model, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, category, brand, model, description),
        )
        product_id = cursor.lastrowid

        # Pick only the stores that match this product's category
        matching_store_names = CATEGORY_STORES[category]
        store_prices = _build_store_prices(base_price, prod_idx, len(matching_store_names))

        for store_idx, (store_name, current_price) in enumerate(zip(matching_store_names, store_prices)):
            store_id = store_id_by_name[store_name]
            store_search_url = _build_store_search_url(store_name, name)
            cursor.execute(
                """
                INSERT INTO offers (
                    product_id, store_id, price, currency, product_url, fetched_at, data_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (product_id, store_id, current_price, "INR", store_search_url, now_iso, "demo"),
            )
            offer_id = cursor.lastrowid
            total_offers += 1

            history_prices = _build_history_series(current_price, prod_idx, store_idx)
            history_records = [
                (offer_id, rec_price, rec_at)
                for rec_price, rec_at in zip(history_prices, history_timestamps)
            ]
            cursor.executemany(
                """
                INSERT INTO price_history (offer_id, recorded_price, recorded_at)
                VALUES (?, ?, ?)
                """,
                history_records,
            )
            total_history += len(history_records)

    conn.commit()
    conn.close()
    print(
        f"Seeded {len(DEMO_PRODUCTS)} demo products, {len(stores)} demo stores, "
        f"{total_offers} offers, and {total_history} price history points into {DB_PATH}"
    )


if __name__ == "__main__":
    seed_database()
