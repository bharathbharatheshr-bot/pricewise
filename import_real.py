import csv, sqlite3
from datetime import datetime

c = sqlite3.connect("pricewise.db")
stores = {n.strip(): i for i, n in c.execute("select store_id, store_name from stores")}
now = datetime.now().isoformat(timespec="seconds")
pids, added, skipped = {}, 0, 0

with open("real_products.csv", newline="", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        name, store = r["product_name"].strip(), r["store"].strip()
        url, ptxt = r["url"].strip(), r["price"].replace(",", "").strip()
        if not name or not url or not ptxt:
            skipped += 1
            continue
        if store not in stores:
            print("Unknown store, skipped:", store)
            skipped += 1
            continue
        if name not in pids:
            row = c.execute("select product_id from products where product_name=?", (name,)).fetchone()
            if row:
                pids[name] = row[0]
            else:
                cur = c.execute(
                    "insert into products (product_name, category, brand, model, description) values (?,?,?,?,?)",
                    (name, r["category"].strip(), r["brand"].strip(), r["model"].strip(), r["description"].strip()))
                pids[name] = cur.lastrowid
        price = int(float(ptxt))
        existing = c.execute("select offer_id, price from offers where product_id=? and store_id=? and product_url=?",
                             (pids[name], stores[store], url)).fetchone()
        if existing:
            if existing[1] != price:
                c.execute("update offers set price=?, fetched_at=? where offer_id=?", (price, now, existing[0]))
                c.execute("insert into price_history (offer_id, recorded_price, recorded_at) values (?,?,?)",
                          (existing[0], price, now))
            skipped += 1
            continue
        cur = c.execute(
            "insert into offers (product_id, store_id, price, currency, product_url, fetched_at, data_status) values (?,?,?,?,?,?,?)",
            (pids[name], stores[store], price, "INR", url, now, "verified"))
        c.execute("insert into price_history (offer_id, recorded_price, recorded_at) values (?,?,?)",
                  (cur.lastrowid, price, now))
        added += 1

c.commit()
print("Offers added:", added, "| rows skipped:", skipped)