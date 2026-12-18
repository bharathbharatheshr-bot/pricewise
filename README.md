# PriceWise - Smart Product Price Comparison (BCS586)

## Setup (Windows)
1. Install Python from python.org (tick "Add Python to PATH") and VS Code.
2. Open the project folder in VS Code, then open Terminal -> New Terminal.
3. Run these one at a time:
```
py -m venv venv
venv\Scripts\activate
py -m pip install -r requirements.txt
py app.py
```
4. Open 127.0.0.1:5000 in Chrome (Ctrl + L, type the address).

## Rules
- Never run seed.py. It deletes all products.
- Back up pricewise.db before changing anything.
- Add products only with import_all.py or add_indian_products.py. They skip duplicates.
- Stop the site with Ctrl + C.

## Files
- app.py: routes, search, security (rate limit, headers)
- connectors.py: imports products from the DummyJSON API
- templates/: HTML pages. static/: CSS and JS
- pricewise.db: SQLite database
