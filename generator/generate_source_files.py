"""
generate_source_files.py

Generates synthetic retail source files simulating daily data exports from
three sales channels:

  1. web_sales.csv           — e-commerce website orders
  2. marketplace_sales.json  — third-party marketplace (Amazon-style)
  3. pos_transactions.csv    — in-store point-of-sale transactions

Each source intentionally uses different column names, date formats, and
conventions — exactly as you'd find in a real multi-channel retail business
where each system was built independently. The staging dbt models unify them.

Usage:
    # Full historical load (30 days) — run once at project start
    python generator/generate_source_files.py --mode full

    # Daily incremental load — Airflow calls this every morning
    python generator/generate_source_files.py --mode incremental --date 2026-06-23

    # Override record counts
    python generator/generate_source_files.py --mode full --web 500 --marketplace 300 --pos 200

Output (default):
    data/web_sales.csv
    data/marketplace_sales.json
    data/pos_transactions.csv
"""

import argparse
import csv
import json
import logging
import os
import random
import uuid
from datetime import date, datetime, timedelta, timezone


def _uuid4() -> str:
    # uuid.uuid4() draws from OS entropy and ignores random.seed().
    # This wrapper uses Python's seeded random so output is reproducible
    # when --seed is passed (useful for testing).
    return str(uuid.UUID(int=random.getrandbits(128), version=4))

# --- Logging setup -------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# --- Default record counts -----------------------------------------------
DEFAULT_WEB_FULL         = 200
DEFAULT_MARKETPLACE_FULL = 150
DEFAULT_POS_FULL         = 100

# Incremental mode: realistic daily volume (roughly 1/30 of the full load)
DEFAULT_WEB_INCREMENTAL         = 20
DEFAULT_MARKETPLACE_INCREMENTAL = 15
DEFAULT_POS_INCREMENTAL         = 10

# --- Reference data ------------------------------------------------------
PRODUCTS = [
    {"sku": "SKU-001", "asin": "B001A", "item_code": "ITM-001", "name": "Wireless Headphones",  "price": 79.99},
    {"sku": "SKU-002", "asin": "B002A", "item_code": "ITM-002", "name": "Laptop Stand",          "price": 34.99},
    {"sku": "SKU-003", "asin": "B003A", "item_code": "ITM-003", "name": "USB-C Hub",              "price": 49.99},
    {"sku": "SKU-004", "asin": "B004A", "item_code": "ITM-004", "name": "Mechanical Keyboard",    "price": 129.99},
    {"sku": "SKU-005", "asin": "B005A", "item_code": "ITM-005", "name": "Webcam HD",              "price": 89.99},
    {"sku": "SKU-006", "asin": "B006A", "item_code": "ITM-006", "name": "Monitor Light Bar",      "price": 44.99},
    {"sku": "SKU-007", "asin": "B007A", "item_code": "ITM-007", "name": "Mouse Pad XL",           "price": 19.99},
    {"sku": "SKU-008", "asin": "B008A", "item_code": "ITM-008", "name": "Cable Management Kit",   "price": 14.99},
]

STORE_IDS = ["STORE-PAR-01", "STORE-PAR-02", "STORE-LYO-01"]

FIRST_NAMES = ["alice", "bob", "carol", "dave", "emma", "felix", "grace", "hugo"]
DOMAINS     = ["gmail.com", "yahoo.com", "outlook.com", "proton.me"]


# --- Helpers -------------------------------------------------------------

def random_datetime_in_window(start: datetime, end: datetime) -> datetime:
    """Return a random UTC datetime within [start, end]."""
    delta_seconds = int((end - start).total_seconds())
    return start + timedelta(seconds=random.randint(0, delta_seconds))


def random_customer_email() -> str:
    return f"{random.choice(FIRST_NAMES)}{random.randint(100, 999)}@{random.choice(DOMAINS)}"


def date_window(target_date: date, mode: str):
    """
    Return (start, end) as UTC datetimes for the generation window.

    incremental: midnight-to-midnight on target_date (one day of data)
    full:        30 days ending at end-of-day on target_date
    """
    end = datetime(target_date.year, target_date.month, target_date.day,
                   23, 59, 59, tzinfo=timezone.utc)
    if mode == "incremental":
        start = datetime(target_date.year, target_date.month, target_date.day,
                         0, 0, 0, tzinfo=timezone.utc)
    else:
        start = end - timedelta(days=30)
    return start, end


# --- Generators ----------------------------------------------------------

def generate_web_sales(n: int, start: datetime, end: datetime) -> list[dict]:
    """
    Web sales CSV columns:
        order_id, customer_email, product_sku, qty, unit_price,
        order_date, discount_pct

    order_date: YYYY-MM-DD (date only — no time component).
    discount_pct: integer 0-20.
    """
    rows = []
    for _ in range(n):
        product = random.choice(PRODUCTS)
        rows.append({
            "order_id":       _uuid4(),
            "customer_email": random_customer_email(),
            "product_sku":    product["sku"],
            "qty":            random.randint(1, 3),
            "unit_price":     product["price"],
            "order_date":     random_datetime_in_window(start, end).strftime("%Y-%m-%d"),
            "discount_pct":   random.randint(0, 20),
        })
    return rows


def generate_marketplace_sales(n: int, start: datetime, end: datetime) -> list[dict]:
    """
    Marketplace JSON — different field names, Unix timestamp date, includes fee:
        transaction_id, buyer_id, asin, quantity, sale_price,
        transaction_date, marketplace_fee

    transaction_date: Unix timestamp (seconds since epoch).
    buyer_id: opaque ID — marketplace doesn't share buyer contact details.
    """
    records = []
    for _ in range(n):
        product   = random.choice(PRODUCTS)
        sale_price = round(product["price"] * random.uniform(0.9, 1.1), 2)
        records.append({
            "transaction_id":  _uuid4(),
            "buyer_id":        f"AMZ-BUYER-{random.randint(10000, 99999)}",
            "asin":            product["asin"],
            "quantity":        random.randint(1, 2),
            "sale_price":      sale_price,
            "transaction_date": int(random_datetime_in_window(start, end).timestamp()),
            "marketplace_fee": round(sale_price * 0.15, 2),
        })
    return records


def generate_pos_transactions(n: int, start: datetime, end: datetime) -> list[dict]:
    """
    POS CSV — store-specific European conventions:
        receipt_id, loyalty_card_num, item_code, units, price_per_unit,
        txn_datetime, store_id

    txn_datetime: DD/MM/YYYY HH:MM (European format, common in French POS systems).
    loyalty_card_num: NULL ~30% of the time (customer didn't scan card).
    """
    rows = []
    for _ in range(n):
        product = random.choice(PRODUCTS)
        rows.append({
            "receipt_id":       f"RCP-{random.randint(100000, 999999)}",
            "loyalty_card_num": f"LYL-{random.randint(10000, 99999)}" if random.random() > 0.3 else "",
            "item_code":        product["item_code"],
            "units":            random.randint(1, 4),
            "price_per_unit":   product["price"],
            "txn_datetime":     random_datetime_in_window(start, end).strftime("%d/%m/%Y %H:%M"),
            "store_id":         random.choice(STORE_IDS),
        })
    return rows


# --- I/O -----------------------------------------------------------------

def save_csv(rows: list[dict], filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    log.info("Saved %d rows → %s", len(rows), filepath)


def save_json(records: list[dict], filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)
    log.info("Saved %d records → %s", len(records), filepath)


# --- CLI -----------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate synthetic retail source files.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        choices=["full", "incremental"],
        default="full",
        help=(
            "full: 30 days of history (for initial load). "
            "incremental: one day of data for --date (for daily Airflow runs). "
            "Default: full"
        ),
    )
    parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help=(
            "Target date in YYYY-MM-DD format. "
            "In incremental mode, data is generated for this date only. "
            "In full mode, this is the end date of the 30-day window. "
            "Default: today. Airflow passes {{ ds }} here."
        ),
    )
    parser.add_argument(
        "--output-dir",
        default="data",
        help="Directory to write output files into. Default: data/",
    )
    parser.add_argument(
        "--web",
        type=int,
        default=None,
        help="Number of web sales records to generate. Defaults depend on --mode.",
    )
    parser.add_argument(
        "--marketplace",
        type=int,
        default=None,
        help="Number of marketplace sales records to generate.",
    )
    parser.add_argument(
        "--pos",
        type=int,
        default=None,
        help="Number of POS transaction records to generate.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Random seed for reproducible output. Useful for testing.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    # Parse target date
    try:
        target_date = date.fromisoformat(args.date)
    except ValueError:
        log.error("Invalid --date value '%s'. Expected YYYY-MM-DD.", args.date)
        raise SystemExit(1)

    # Apply seed if provided
    if args.seed is not None:
        random.seed(args.seed)
        log.info("Random seed set to %d (reproducible output).", args.seed)

    # Resolve record counts: explicit arg > mode default
    if args.mode == "incremental":
        n_web         = args.web         or DEFAULT_WEB_INCREMENTAL
        n_marketplace = args.marketplace or DEFAULT_MARKETPLACE_INCREMENTAL
        n_pos         = args.pos         or DEFAULT_POS_INCREMENTAL
    else:
        n_web         = args.web         or DEFAULT_WEB_FULL
        n_marketplace = args.marketplace or DEFAULT_MARKETPLACE_FULL
        n_pos         = args.pos         or DEFAULT_POS_FULL

    start, end = date_window(target_date, args.mode)

    log.info(
        "Mode: %s | Date: %s | Window: %s → %s",
        args.mode, target_date, start.date(), end.date(),
    )
    log.info(
        "Generating %d web / %d marketplace / %d POS records.",
        n_web, n_marketplace, n_pos,
    )

    web         = generate_web_sales(n_web, start, end)
    marketplace = generate_marketplace_sales(n_marketplace, start, end)
    pos         = generate_pos_transactions(n_pos, start, end)

    out = args.output_dir
    save_csv(web,         f"{out}/web_sales.csv")
    save_json(marketplace, f"{out}/marketplace_sales.json")
    save_csv(pos,         f"{out}/pos_transactions.csv")

    total = n_web + n_marketplace + n_pos
    log.info(
        "Done. %d total records written to ./%s/  "
        "(web=%d, marketplace=%d, pos=%d)",
        total, out, n_web, n_marketplace, n_pos,
    )
    log.info("Next step: run ingestion/load_to_snowflake.py to load into Snowflake RAW schema.")


if __name__ == "__main__":
    main()
