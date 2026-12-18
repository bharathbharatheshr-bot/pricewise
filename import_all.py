# import_all.py - ADDS all DummyJSON products. Never deletes anything.
import sqlite3, random, requests
from datetime import datetime, timedelta
from urllib.parse import quote_plus

MAP = {"smartphones":"Mobiles","tablets":"Mobiles","laptops":"Laptops",
 "mobile-accessories":"Accessories","kitchen-accessories":"Kitchen",
 "mens-shirts":"Fashion","mens-shoes":"Fashion","mens-watches":"Fashion",
 "womens-dresses":"Fashion","womens-shoes":"Fashion","womens-watches":"Fashion",
 "womens-bags":"Fashion","womens-jewellery":"Fashion","sunglasses":"Fashion",
 "tops":"Fashion","beauty":"Beauty","fragrances":"Beauty","skin-care":"Beauty",
 "groceries":"Groceries","furniture":"Home","home-decoration":"Home",
 "sports-accessories":"Sports"}

STORES = {"Fashion":["Amazon","Flipkart","Myntra","Ajio"],
 "Groceries":["Amazon","Flipkart","BigBasket"],
 "Beauty":["Amazon","Flipkart","Tata CLiQ"],
 "Home":["Amazon","Flipkart","Tata CLiQ"],
 "Sports":["Amazon","Flipkart","Tata CLiQ"]}
DEFAULT = ["Amazon","Flipkart","Croma","Reliance Digital"]

URLS = {"Amazon":"https://www.amazon.in/s?k=","Flipkart":"https://www.flipkart.com/search?q=",
 "Croma":"https://www.croma.com/searchB?q=","Reliance Digital":"https://www.reliancedigital.in/search?q=",
 "Tata CLiQ":"https://www.tatacliq.com/search/?searchCategory=all&text=",
 "Myntra":"https://www.myntra.com/","Ajio":"https://www.ajio.com/search/?text=",
 "BigBasket":"https://www.bigbasket.com/ps/?q=","DummyJSON":"https://dummyjson.com/products/search?q="}

def insert(db, table, data):
    cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
    data = {k: v for k, v in data.items() if k in cols}
    sql = f"INSERT INTO {table}({','.join(data)}) VALUES({','.join('?'*len(data))})"
    return db.execute(sql, list(data.values()))

def store_id(db, name):
    row = db.execute("SELECT store_id FROM stores WHERE store_name=?", (name,)).fetchone()
    if row: return row[0]
    return insert(db, "stores", {"store_name": name, "source_type": "retailer"}).lastrowid

def add_offer(db, pid, name, title, price, status, now):
    url = URLS[name] + quote_plus(title)
    oid = insert(db, "offers", {"product_id": pid, "store_id": store_id(db, name),
        "price": price, "currency": "INR", "product_url": url,
        "fetched_at": now.isoformat(timespec="seconds"), "data_status": status}).lastrowid
    for d in range(30, -1, -3):
        insert(db, "price_history", {"offer_id": oid,
            "recorded_price": round(price * random.uniform(0.95, 1.08)),
            "recorded_at": (now - timedelta(days=d)).date().isoformat()})

try:
    items = requests.get("https://dummyjson.com/products?limit=0", timeout=15).json()["products"]
except Exception as e:
    raise SystemExit(f"API failed: {e}")

db = sqlite3.connect("pricewise.db")
now = datetime.now()
added = skipped = 0
for p in items:
    cat = MAP.get(p.get("category"))
    title = p.get("title", "")[:100]
    if not cat or not title or db.execute(
            "SELECT 1 FROM products WHERE product_name=?", (title,)).fetchone():
        skipped += 1
        continue
    base = round(p.get("price", 10) * 83)
    brand = p.get("brand") or "Generic"
    pid = insert(db, "products", {"product_name": title, "category": cat, "brand": brand,
        "model": str(p.get("sku", ""))[:40], "description": (p.get("description") or "")[:300],
        "thumbnail": p.get("thumbnail"), "image_url": p.get("thumbnail")}).lastrowid
    add_offer(db, pid, "DummyJSON", title, base, "live", now)
    for s in STORES.get(cat, DEFAULT):
        add_offer(db, pid, s, title, round(base * random.uniform(0.94, 1.08)), "demo", now)
    added += 1
db.commit()
print(f"Added {added}, skipped {skipped}")
print("Total products:", db.execute("SELECT COUNT(*) FROM products").fetchone()[0])
db.close()