"""
add_indian_products.py - Safely appends 90 popular Indian-market demo products
to an existing pricewise.db without dropping tables or deleting existing data.
Run with: py add_indian_products.py
"""

import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pricewise.db")

# Stores used across categories (BigBasket added for Groceries/daily essentials)
ALL_STORES = [
    ("Amazon", "demo"),
    ("Flipkart", "demo"),
    ("Myntra", "demo"),
    ("Ajio", "demo"),
    ("Croma", "demo"),
    ("Reliance Digital", "demo"),
    ("Tata CLiQ", "demo"),
    ("BigBasket", "demo"),
]

# Category-to-store mapping (4 to 6 fitting stores per category)
CATEGORY_STORES = {
    "Mobiles": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Laptops": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Accessories": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Appliances": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Kitchen": ["Amazon", "Flipkart", "Croma", "Reliance Digital", "Tata CLiQ"],
    "Fashion": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
    "Beauty": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ", "BigBasket"],
    "Groceries": ["BigBasket", "Amazon", "Flipkart", "Tata CLiQ"],
    "Home": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
    "Books": ["Amazon", "Flipkart", "Tata CLiQ", "BigBasket"],
    "Sports": ["Amazon", "Flipkart", "Myntra", "Ajio", "Tata CLiQ"],
}


def _ensure_tables(cursor):
    """Create tables only if missing; never drop or delete existing records."""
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


def _ensure_stores(cursor):
    """Ensure all required Indian store rows exist and return a name -> store_id map."""
    for store_name, source_type in ALL_STORES:
        existing = cursor.execute(
            "SELECT store_id FROM stores WHERE LOWER(store_name) = LOWER(?)",
            (store_name,),
        ).fetchone()
        if existing is None:
            cursor.execute(
                "INSERT INTO stores (store_name, source_type) VALUES (?, ?)",
                (store_name, source_type),
            )

    rows = cursor.execute("SELECT store_id, store_name FROM stores").fetchall()
    return {name: sid for sid, name in rows}


def _round_inr(raw_price):
    """Round approximate INR prices neatly."""
    value = max(49, int(round(raw_price)))
    if value >= 10000:
        return int(round(value / 50.0) * 50)
    if value >= 1000:
        return int(round(value / 10.0) * 10)
    if value >= 200:
        return int(round(value / 5.0) * 5)
    return value


def _build_store_prices(base_price, product_index, store_count):
    """Produce slightly different realistic INR prices for each store."""
    spreads = [-0.040, -0.018, 0.004, 0.021, 0.038, 0.055]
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
    """Generate 10 price history points ending at final_price."""
    patterns = [
        [1.06, 1.05, 1.07, 1.04, 1.03, 1.05, 1.02, 1.01, 1.02, 1.00],
        [1.04, 1.06, 1.05, 1.03, 1.04, 1.02, 1.03, 1.01, 0.99, 1.00],
        [1.08, 1.06, 1.05, 1.06, 1.04, 1.02, 1.01, 1.02, 1.01, 1.00],
        [1.03, 1.04, 1.02, 1.05, 1.03, 1.01, 1.02, 1.00, 1.01, 1.00],
    ]
    pattern = patterns[(product_index + store_index) % len(patterns)]
    series = []
    for idx, mult in enumerate(pattern):
        if idx == len(pattern) - 1:
            series.append(final_price)
        else:
            series.append(_round_inr(final_price * mult))
    return series


def _build_store_search_url(store_name, product_name):
    """Build URL-encoded search URL for the matching Indian store."""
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
    return f"https://www.amazon.in/s?k={encoded}"


# 90 Indian-market and regional demo products across all 11 categories
# Format: (product_name, category, brand, model, description, approx_inr_price)
INDIAN_PRODUCTS = [
    # --- Mobiles (8) ---
    ("Redmi Note 13 5G (128GB)", "Mobiles", "Redmi", "2312DRAABI", "6.67-inch 120Hz AMOLED display, 108MP camera, 5000mAh battery.", 16999),
    ("Realme Narzo 70 Pro 5G (128GB)", "Mobiles", "Realme", "RMX3868", "Sony IMX890 OIS camera, 67W SUPERVOOC fast charging, 120Hz AMOLED.", 18999),
    ("Samsung Galaxy M35 5G (128GB)", "Mobiles", "Samsung", "SM-M356B", "6000mAh battery, 120Hz Super AMOLED, Gorilla Glass Victus+.", 19999),
    ("Samsung Galaxy M15 5G (128GB)", "Mobiles", "Samsung", "SM-M156B", "90Hz Super AMOLED screen with 6000mAh battery and 50MP triple cam.", 12999),
    ("OnePlus Nord CE 4 Lite 5G", "Mobiles", "OnePlus", "CPH2619", "5500mAh battery, 80W SUPERVOOC charge, 120Hz AMOLED screen.", 19999),
    ("POCO X6 Neo 5G (128GB)", "Mobiles", "POCO", "MZB0GGWIN", "Slim 7.69mm bezel-less 120Hz AMOLED phone with 108MP camera.", 13999),
    ("Lava Blaze Curve 5G (128GB)", "Mobiles", "Lava", "LXX504", "3D curved 120Hz AMOLED display, Dimensity 7050 processor.", 17999),
    ("Vivo T3x 5G (128GB)", "Mobiles", "Vivo", "V2338", "Snapdragon 6 Gen 1, 6000mAh battery, dual stereo speakers.", 13499),

    # --- Laptops (8) ---
    ("HP Pavilion 15 (13th Gen Intel i5)", "Laptops", "HP", "15-eg3027TU", "15.6-inch FHD IPS laptop, 16GB RAM, 512GB SSD, B&O audio.", 62990),
    ("Lenovo IdeaPad Slim 3 (Ryzen 5)", "Laptops", "Lenovo", "82XQ008WIN", "15.6-inch FHD anti-glare display, 16GB LPDDR5, 512GB SSD.", 44990),
    ("Dell Inspiron 15 3520 (Core i5)", "Laptops", "Dell", "D560871WIN9B", "12th Gen i5, 120Hz WVA display, 16GB RAM, 512GB NVMe SSD.", 51990),
    ("ASUS Vivobook 16 (Core i5 12th Gen)", "Laptops", "ASUS", "X1605ZAC-MB541WS", "16-inch WUXGA 16:10 display, 16GB RAM, 512GB SSD, MS Office.", 53990),
    ("Acer Aspire Lite 15 (Ryzen 5)", "Laptops", "Acer", "AL15-41", "Metal body thin and light laptop with 16GB RAM and 512GB SSD.", 36990),
    ("HP Victus Gaming Laptop (RTX 3050)", "Laptops", "HP", "15-fa0666TX", "15.6-inch 144Hz FHD display, 12th Gen i5, 16GB RAM, RTX 3050.", 66990),
    ("Lenovo LOQ 15 Gaming (Core i5 12th Gen)", "Laptops", "Lenovo", "15IAX9", "144Hz 100% sRGB display, 16GB DDR5, RTX 3050 6GB graphics.", 69990),
    ("MSI Modern 14 Thin & Light Laptop", "Laptops", "MSI", "C12M-459IN", "1.4kg ultraportable notebook, Core i5, 16GB RAM, 512GB SSD.", 41990),

    # --- Accessories (8) ---
    ("boAt Rockerz 255 Pro+ Neckband Earphones", "Accessories", "boAt", "Rockerz-255-Pro+", "60-hour playback, ASAP fast charge, IPX7 water resistant.", 1099),
    ("boAt Airdopes 141 TWS Earbuds", "Accessories", "boAt", "Airdopes-141", "42H playback, BEAST low-latency mode, ENx clear voice tech.", 1199),
    ("Noise ColorFit Pulse 3 Smartwatch", "Accessories", "Noise", "ColorFit-Pulse-3", "1.96-inch TFT display, Bluetooth calling, 100+ sports modes.", 1499),
    ("Mi Power Bank 3i 20000mAh", "Accessories", "Mi", "PLM18ZM", "18W fast charging triple output power bank with 12-layer protection.", 2149),
    ("Fire-Boltt Ninja Call Pro Plus Smartwatch", "Accessories", "Fire-Boltt", "BSW053", "1.83-inch HD Bluetooth calling watch with AI voice assistant.", 1299),
    ("Boult Audio Z40 Wireless Earbuds", "Accessories", "Boult", "Z40-TWS", "60-hour battery, Zen ENC mic, Type-C fast charging.", 1199),
    ("Portronics Konnect L 65W Type-C Cable", "Accessories", "Portronics", "POR-1607", "Tangle-free braided fast-charging USB-C to Type-C cable (1.2m).", 299),
    ("Ambrane 10000mAh Stylo Power Bank", "Accessories", "Ambrane", "Stylo-10K", "20W Power Delivery compact power bank made in India.", 999),

    # --- Appliances (8) ---
    ("Voltas 1.5 Ton 3 Star Split Inverter AC", "Appliances", "Voltas", "183V-Vectra-Prism", "4-in-1 adjustable mode split AC with copper condenser.", 32990),
    ("LG 7kg 5 Star Front Load Washing Machine", "Appliances", "LG", "FHM1207SDM", "Inverter Direct Drive motor with 6 Motion DD and Hygiene Steam.", 27990),
    ("Whirlpool 240L Triple Door Refrigerator", "Appliances", "Whirlpool", "FP-263D-PROTTON", "Frost-free three-door fridge with active fresh zone.", 25490),
    ("Havells Instanio 3L Instant Water Heater", "Appliances", "Havells", "GHWAIDPWB003", "3000W copper heating element with color-changing LED ring.", 3499),
    ("Crompton Aura Prime 1200mm Ceiling Fan", "Appliances", "Crompton", "CF-AURA-48", "Anti-dust high-speed ceiling fan with double ball bearing.", 2599),
    ("Usha Mist Air Icy Pedestal Fan (400mm)", "Appliances", "Usha", "MA-ICY-400", "Aerodynamic 3-blade high air delivery fan with thermal overload guard.", 2799),
    ("Kent Grand RO+UV+UF Water Purifier", "Appliances", "Kent", "11099", "8-litre wall-mounted purifier with TDS control and mineral retention.", 15999),
    ("Philips HL7756 750W Mixer Grinder", "Appliances", "Philips", "HL7756/00", "Turbo motor with 3 stainless steel jars for tough Indian grinding.", 3699),

    # --- Kitchen (10) ---
    ("Prestige Svachh 5L Aluminium Pressure Cooker", "Kitchen", "Prestige", "20256", "Deep lid spillage control cooker with metallic safety plug.", 1749),
    ("Bajaj GX-8 750W Mixer Grinder", "Kitchen", "Bajaj", "410519", "3 stainless steel jars with 2-in-1 functional blades and motor guard.", 3199),
    ("Milton Thermosteel Flip Lid Flask (1000ml)", "Kitchen", "Milton", "EC-TMS-FIS-0046", "24-hour hot and cold vacuum insulated stainless steel water bottle.", 1049),
    ("Pigeon Favourite 2-Burner Glass Gas Cooktop", "Kitchen", "Pigeon", "12412", "Toughened black glass top with high-efficiency brass burners.", 2399),
    ("Butterfly Smart Glass 3-Burner Gas Stove", "Kitchen", "Butterfly", "Smart-3B", "Spill-proof toughened glass cooktop with heavy-duty pan supports.", 3499),
    ("Preethi Blue Leaf Diamond 750W Mixie", "Kitchen", "Preethi", "MG-214", "Vega W5 motor with 3 jars and flexi-lid for South Indian batters.", 4299),
    ("Hawkins Contura Black 3L Pressure Cooker", "Kitchen", "Hawkins", "CB30", "Hard-anodized curved body cooker for easy stirring and quick heat.", 2149),
    ("Cello Checkers Airtight Container Set (18 Pcs)", "Kitchen", "Cello", "CHKR-18", "BPA-free food-grade pantry storage canisters with stainless lids.", 1399),
    ("Borosil Klip-n-Store Glass Lunch Box Set", "Kitchen", "Borosil", "BLB-3PK", "Microwave-safe borosilicate glass containers with insulated bag.", 1199),
    ("Prestige 1.5L Electric Kettle (PKOSS)", "Kitchen", "Prestige", "PKOSS-1.5", "1500W stainless steel automatic shut-off kettle for tea and water.", 749),

    # --- Fashion (10) ---
    ("Mysore Silk Saree (KSIC Traditional Zari Border)", "Fashion", "KSIC Mysore Silk", "KSIC-MS-101", "Authentic pure mulberry silk saree with rich gold zari pallu.", 18500),
    ("Ilkal Handloom Cotton Silk Saree", "Fashion", "Karnataka Handloom", "ILK-CS-204", "Traditional North Karnataka Ilkal saree with tope teni pallu.", 2899),
    ("Pure Cotton White Dhoti with Gold Zari Border", "Fashion", "Ramraj Cotton", "RC-DH-4M", "Soft combed 100% cotton festive double dhoti (4 metres).", 799),
    ("Men's Cotton Kurta Pyjama Festive Set", "Fashion", "Manyavar", "MNY-KP-112", "Breathable woven cotton straight kurta with drawstring pyjama.", 2499),
    ("Women's Cotton Printed Kurta Palazzo Set", "Fashion", "Fabindia", "FAB-KP-308", "Handblock-inspired cotton kurta paired with flared palazzo.", 2799),
    ("Bata Men's Formal Derby Leather Shoes", "Fashion", "Bata", "8216114", "Classic cushioned formal shoes for office and daily wear.", 1499),
    ("Paragon Max Men's Comfort Walk Sandals", "Fashion", "Paragon", "PG-MAX-8801", "Durable everyday velcro strap sandals with anti-skid sole.", 549),
    ("Woodland Men's Camel Leather Outdoor Shoes", "Fashion", "Woodland", "GC-1865115", "Nubuck leather trekking and casual shoes with rugged lug sole.", 3299),
    ("Bata Women's Comfit Everyday Block Heels", "Fashion", "Bata", "6616322", "Soft padded insole slip-on heels designed for all-day comfort.", 1199),
    ("Allen Solly Men's Slim Fit Cotton Shirt", "Fashion", "Allen Solly", "ASSF-SL-55", "100% cotton solid workwear shirt with buttoned cuffs.", 1599),

    # --- Beauty (8) ---
    ("Mysore Sandal Gold Soap (125g Pack of 3)", "Beauty", "Mysore Sandal", "KSDL-GOLD-3", "Enriched with pure natural sandalwood oil and moisturizers.", 420),
    ("Mysore Sandal Classic Soap (150g Pack of 4)", "Beauty", "Mysore Sandal", "KSDL-CL-4", "Traditional Karnataka sandalwood oil bathing bar combo.", 360),
    ("Patanjali Saundarya Aloe Vera Gel (150ml)", "Beauty", "Patanjali", "PAT-AVG-150", "Multipurpose herbal aloe vera skin and hair care gel.", 110),
    ("Patanjali Dant Kanti Natural Toothpaste (200g x 2)", "Beauty", "Patanjali", "PAT-DK-400", "Ayurvedic herbal toothpaste with neem, clove, and pudina.", 210),
    ("Himalaya Purifying Neem Face Wash (200ml)", "Beauty", "Himalaya", "HIM-NFW-200", "Soap-free herbal formulation with neem and turmeric for clear skin.", 245),
    ("Vicco Turmeric Skin Cream (70g)", "Beauty", "Vicco", "VIC-TC-70", "Ayurvedic turmeric and sandalwood oil daily skincare cream.", 235),
    ("Mamaearth Onion Hair Fall Control Shampoo (400ml)", "Beauty", "Mamaearth", "ME-ON-400", "Sulfate-free shampoo with onion seed oil and plant keratin.", 499),
    ("Dabur Gulabari Premium Rose Water (250ml)", "Beauty", "Dabur", "DAB-GRW-250", "Natural skin toner and cleanser made with rose extracts.", 95),

    # --- Groceries (8) ---
    ("Tata Tea Gold Leaf Tea (500g)", "Groceries", "Tata Tea", "TT-GOLD-500", "Assam CTC tea blended with 15% gently rolled long leaves.", 315),
    ("Saffola Gold Blended Edible Oil (5L Jar)", "Groceries", "Saffola", "SAF-GLD-5L", "Heart-healthy rice bran and corn oil blend with LOSORB technology.", 940),
    ("Aashirvaad Shudh Chakki Whole Wheat Atta (10kg)", "Groceries", "Aashirvaad", "AAS-MP-10K", "100% MP Sharbati wheat flour for soft and fluffy rotis.", 495),
    ("Patanjali Cow's Pure Desi Ghee (1L Jar)", "Groceries", "Patanjali", "PAT-CG-1L", "Traditional granular cow ghee for daily Indian cooking.", 650),
    ("Fortune Sunlite Refined Sunflower Oil (5L Jar)", "Groceries", "Fortune", "FOR-SUN-5L", "Light refined sunflower oil fortified with Vitamins A and D.", 760),
    ("Tata Sampann Unpolished Toor Dal (1kg)", "Groceries", "Tata Sampann", "TS-TD-1K", "High-protein unpolished arhar dal retaining natural nutrients.", 215),
    ("MTR Instant Rava Idli Mix (500g Pack of 2)", "Groceries", "MTR", "MTR-RI-1KG", "Authentic South Indian semolina idli mix with cashew and spices.", 270),
    ("Bru Instant Coffee Powder (200g Pouch)", "Groceries", "Bru", "BRU-INS-200", "Rich South Indian roasted coffee-chicory blend.", 395),

    # --- Home (8) ---
    ("Channapatna Wooden Lacquerware Toy Train Set", "Home", "Channapatna Crafts", "CHP-TRN-01", "GI-tagged handcrafted natural vegetable-dye wooden toy train.", 699),
    ("Channapatna Wooden Kitchen Play Set (12 Pcs)", "Home", "Channapatna Crafts", "CHP-KIT-12", "Eco-friendly traditional Karnataka artisan lacquered wooden toys.", 849),
    ("Stainless Steel Dinner Set & Utensils (24 Pcs)", "Home", "Vinod Steel", "VND-DS-24", "Mirror-finish food-grade stainless steel thali, katori, and spoon set.", 2199),
    ("Heavy Gauge Steel Storage Dabba Set (5 Pcs)", "Home", "Neelam Steel", "NLM-DB-5", "Stackable airtight stainless steel kitchen and pantry canisters.", 999),
    ("Jaipur Block Print Cotton King Bedsheet", "Home", "Fabindia", "FAB-BS-K1", "100% cotton double king-size bedsheet with 2 pillow covers.", 1699),
    ("Cello Novelty Plastic Multipurpose Cabinet", "Home", "Cello", "CEL-CAB-04", "Easy-assemble sturdy plastic home storage organizer with 4 shelves.", 2499),
    ("Wakefit Reversible Microfiber Double Comforter", "Home", "Wakefit", "WKF-CMF-200", "Lightweight 200 GSM all-season breathable AC duvet.", 1499),
    ("Brass Traditional Akhand Diya with Glass Cover", "Home", "CraftVatika", "CV-DIY-02", "Pure brass pooja oil lamp with borosilicate wind-guard chimney.", 449),

    # --- Books (8) ---
    ("Parva (Kannada Novel by S.L. Bhyrappa)", "Books", "Sahitya Bhandara", "ISBN-KN-901", "Renowned Kannada epic retelling of the Mahabharata.", 450),
    ("Malegalalli Madumagalu (Kannada Novel by Kuvempu)", "Books", "Udayaravi Prakashana", "ISBN-KN-902", "Classic Kannada literary masterpiece set in the Malnad hills.", 520),
    ("Jugari Cross (Kannada Novel by Poornachandra Tejaswi)", "Books", "Pustaka Prakashana", "ISBN-KN-903", "Gripping Kannada thriller set in the Western Ghats.", 260),
    ("Mookajjiya Kanasugalu (Kannada Classic by Shivaram Karanth)", "Books", "Sapna Book House", "ISBN-KN-904", "Jnanpith Award-winning Kannada philosophical novel.", 240),
    ("Classmate Long Notebook Single Line (Pack of 6)", "Books", "Classmate", "CLM-NB-172", "172-page eco-friendly smooth white paper school notebooks.", 360),
    ("Nataraj HB Pencils & Stationery School Pack (20 Pcs)", "Books", "Nataraj", "NAT-ST-20", "Bonded lead pencils with erasers, sharpeners, and scale.", 160),
    ("Camlin Scholar Mathematical Geometry Box", "Books", "Camlin", "CAM-GEO-01", "Rust-resistant compass, divider, protractor, and set squares.", 145),
    ("Wings of Fire: An Autobiography (A.P.J. Abdul Kalam)", "Books", "Universities Press", "ISBN-978817371", "Inspiring life story of India's Missile Man and former President.", 325),

    # --- Sports (6) ---
    ("Nivia Storm Football (Size 5)", "Sports", "Nivia", "FB-288YL", "Moulded rubber football suitable for hard ground and grass.", 449),
    ("Cosco Kashmir Willow Cricket Bat (Full Size)", "Sports", "Cosco", "CB-KW-SH", "Short-handle Kashmir willow bat with rubber grip for tennis/leather ball.", 1199),
    ("Yonex GR 303 Badminton Racket Set (2 Rackets)", "Sports", "Yonex", "GR-303-SET", "Aluminium frame badminton rackets with full cover and shuttlecocks.", 1149),
    ("Strauss Anti-Skid EVA Yoga Mat (6mm)", "Sports", "Strauss", "YM-6MM-BL", "Cushioned workout and yoga mat with carry strap.", 599),
    ("Cosco Championship Tennis Balls (Pack of 3)", "Sports", "Cosco", "TB-CH-3", "High-bounce pressurized felt balls for cricket and tennis.", 260),
    ("Nivia Ball Bearing Speed Skipping Rope", "Sports", "Nivia", "SR-668", "Adjustable tangle-free fitness jump rope with foam grip handles.", 220),
]


def add_indian_products(db_path=None):
    """Add Indian-market demo products to existing DB without deleting or dropping."""
    target_db = db_path or DB_PATH
    conn = sqlite3.connect(target_db)

    try:
        cursor = conn.cursor()
        _ensure_tables(cursor)
        store_id_by_name = _ensure_stores(cursor)

        now_utc = datetime.now(timezone.utc)
        now_iso = now_utc.strftime("%Y-%m-%d %H:%M:%S UTC")

        # 10 timestamps spanning the last 27 days (3-day intervals ending now)
        history_timestamps = [
            (now_utc - timedelta(days=3 * (9 - idx))).strftime("%Y-%m-%d %H:%M:%S UTC")
            for idx in range(10)
        ]

        added_products = 0
        skipped_products = 0
        added_offers = 0
        added_history = 0

        for prod_idx, (name, category, brand, model, description, base_price) in enumerate(INDIAN_PRODUCTS):
            # Skip any product that already exists (case-insensitive)
            existing = cursor.execute(
                "SELECT product_id FROM products WHERE LOWER(product_name) = LOWER(?)",
                (name,),
            ).fetchone()
            if existing is not None:
                skipped_products += 1
                continue

            cursor.execute(
                """
                INSERT INTO products (product_name, category, brand, model, description)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, category, brand, model, description),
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
                added_history += len(history_records)

        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "added_products": added_products,
        "skipped_products": skipped_products,
        "added_offers": added_offers,
        "added_history": added_history,
    }


if __name__ == "__main__":
    summary = add_indian_products()
    print(
        f"Added {summary['added_products']} products ({summary['added_offers']} offers, "
        f"{summary['added_history']} price history points); skipped {summary['skipped_products']} existing."
    )
