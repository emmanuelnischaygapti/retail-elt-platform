"""
test_generator.py

Unit tests for generate_source_files.py.

Run with:
    pytest tests/test_generator.py -v

These tests run without AWS, Snowflake, or any external service.
They verify the generator's data shapes, field constraints, and
incremental vs full mode behaviour.
"""

import sys
import os
from datetime import date, datetime, timezone, timedelta

# Add project root to path so we can import the generator
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from generator.generate_source_files import (
    generate_web_sales,
    generate_marketplace_sales,
    generate_pos_transactions,
    date_window,
    random_customer_email,
)


# --- date_window ---------------------------------------------------------

def test_date_window_full_covers_30_days():
    target = date(2026, 6, 23)
    start, end = date_window(target, "full")
    assert (end - start).days == 30


def test_date_window_incremental_is_single_day():
    target = date(2026, 6, 23)
    start, end = date_window(target, "incremental")
    assert start.date() == target
    assert end.date() == target
    assert start.hour == 0 and start.minute == 0
    assert end.hour == 23 and end.minute == 59


def test_date_window_end_is_utc():
    _, end = date_window(date(2026, 6, 23), "full")
    assert end.tzinfo is not None


# --- generate_web_sales --------------------------------------------------

def _web_window():
    return date_window(date(2026, 6, 23), "full")


def test_web_sales_row_count():
    start, end = _web_window()
    rows = generate_web_sales(50, start, end)
    assert len(rows) == 50


def test_web_sales_required_fields():
    start, end = _web_window()
    rows = generate_web_sales(5, start, end)
    required = {"order_id", "customer_email", "product_sku", "qty",
                "unit_price", "order_date", "discount_pct"}
    for row in rows:
        assert required == set(row.keys()), f"Missing fields: {required - set(row.keys())}"


def test_web_sales_order_ids_are_unique():
    start, end = _web_window()
    rows = generate_web_sales(200, start, end)
    ids = [r["order_id"] for r in rows]
    assert len(ids) == len(set(ids)), "Duplicate order_ids found"


def test_web_sales_date_format():
    start, end = _web_window()
    rows = generate_web_sales(10, start, end)
    for row in rows:
        # Must parse as YYYY-MM-DD without raising
        parsed = datetime.strptime(row["order_date"], "%Y-%m-%d")
        assert parsed is not None


def test_web_sales_discount_in_range():
    start, end = _web_window()
    rows = generate_web_sales(100, start, end)
    for row in rows:
        assert 0 <= row["discount_pct"] <= 20, f"discount_pct out of range: {row['discount_pct']}"


def test_web_sales_qty_positive():
    start, end = _web_window()
    rows = generate_web_sales(50, start, end)
    for row in rows:
        assert row["qty"] >= 1


def test_web_sales_dates_within_window():
    target = date(2026, 6, 15)
    start, end = date_window(target, "incremental")
    rows = generate_web_sales(50, start, end)
    for row in rows:
        d = datetime.strptime(row["order_date"], "%Y-%m-%d").date()
        assert d == target, f"Expected {target}, got {d}"


# --- generate_marketplace_sales ------------------------------------------

def test_marketplace_row_count():
    start, end = _web_window()
    records = generate_marketplace_sales(30, start, end)
    assert len(records) == 30


def test_marketplace_required_fields():
    start, end = _web_window()
    records = generate_marketplace_sales(5, start, end)
    required = {"transaction_id", "buyer_id", "asin", "quantity",
                "sale_price", "transaction_date", "marketplace_fee"}
    for rec in records:
        assert required == set(rec.keys())


def test_marketplace_transaction_date_is_unix_timestamp():
    start, end = _web_window()
    records = generate_marketplace_sales(10, start, end)
    for rec in records:
        # Must be an integer and convertible to a datetime
        assert isinstance(rec["transaction_date"], int)
        dt = datetime.fromtimestamp(rec["transaction_date"], tz=timezone.utc)
        assert dt >= start and dt <= end


def test_marketplace_fee_is_15_pct_of_sale_price():
    start, end = _web_window()
    records = generate_marketplace_sales(50, start, end)
    for rec in records:
        expected_fee = round(rec["sale_price"] * 0.15, 2)
        assert abs(rec["marketplace_fee"] - expected_fee) < 0.01


def test_marketplace_buyer_ids_prefixed():
    start, end = _web_window()
    records = generate_marketplace_sales(20, start, end)
    for rec in records:
        assert rec["buyer_id"].startswith("AMZ-BUYER-")


# --- generate_pos_transactions -------------------------------------------

def test_pos_row_count():
    start, end = _web_window()
    rows = generate_pos_transactions(40, start, end)
    assert len(rows) == 40


def test_pos_required_fields():
    start, end = _web_window()
    rows = generate_pos_transactions(5, start, end)
    required = {"receipt_id", "loyalty_card_num", "item_code", "units",
                "price_per_unit", "txn_datetime", "store_id"}
    for row in rows:
        assert required == set(row.keys())


def test_pos_datetime_format():
    start, end = _web_window()
    rows = generate_pos_transactions(20, start, end)
    for row in rows:
        # Must parse as DD/MM/YYYY HH:MM
        parsed = datetime.strptime(row["txn_datetime"], "%d/%m/%Y %H:%M")
        assert parsed is not None


def test_pos_loyalty_card_nullable():
    """About 30% of POS rows should have empty loyalty_card_num."""
    import random
    random.seed(42)
    start, end = _web_window()
    rows = generate_pos_transactions(500, start, end)
    null_count = sum(1 for r in rows if r["loyalty_card_num"] == "")
    # Expect roughly 30% nulls — allow a generous range (15-45%) for random variance
    ratio = null_count / len(rows)
    assert 0.15 <= ratio <= 0.45, f"Unexpected null loyalty card ratio: {ratio:.2%}"


def test_pos_store_ids_valid():
    from generator.generate_source_files import STORE_IDS
    start, end = _web_window()
    rows = generate_pos_transactions(50, start, end)
    for row in rows:
        assert row["store_id"] in STORE_IDS


# --- random_customer_email -----------------------------------------------

def test_customer_email_format():
    for _ in range(20):
        email = random_customer_email()
        assert "@" in email
        local, domain = email.split("@", 1)
        assert len(local) > 0
        assert "." in domain


# --- Reproducibility with seed -------------------------------------------

def test_seed_produces_identical_output():
    import random
    start, end = _web_window()

    random.seed(99)
    rows_a = generate_web_sales(20, start, end)

    random.seed(99)
    rows_b = generate_web_sales(20, start, end)

    assert rows_a == rows_b, "Same seed should produce identical output"
