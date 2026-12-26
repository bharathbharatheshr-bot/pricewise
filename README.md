# PriceWise - Smart Product Price Comparison (BCS586)

## Setup (Windows)
1. Install Python from python.org (tick "Add Python to PATH") and VS Code.
2. Open the project folder in VS Code, then open Terminal -> New Terminal.
3. Run these commands:
```powershell
py -m venv venv
venv\Scripts\activate
py -m pip install -r requirements.txt
py app.py
```
4. Open `http://127.0.0.1:5000` in your browser.

## Managing Products & Store Links
- `py add_real.py` — interactively add a new real product with store URLs and prices (updates `real_products.csv` and `pricewise.db`).
- `py import_real.py` — import or update verified offers from `real_products.csv` into `pricewise.db`.
- `py verify_links.py` — test verified store URLs in `pricewise.db` for broken links.
- `py seed_catalog.py` — rebuild the 550-product catalog (50 products across 11 categories) while preserving verified rows from `real_products.csv`.

## Project Files
- `app.py`: Flask routes, search, pagination, rate limiting, and security headers
- `seed_catalog.py` / `import_real.py` / `add_real.py` / `verify_links.py`: catalog & link management scripts
- `real_products.csv`: verified direct product URLs and prices
- `templates/` & `static/`: Jinja templates, CSS, JS, and category product icons
- `pricewise.db`: SQLite database
