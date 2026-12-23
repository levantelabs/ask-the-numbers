"""The clean layer: what each number means, written once, as rules a person can read and switch.

Claude never sees the raw data. Its SQL runs on a copy in memory that holds only the clean tables below, and can only read.
"""
import sqlite3
import threading
import time
from functools import lru_cache

from .shop import ready

RULES = {
    "no_tests": "Leave out test orders",
    "no_cancelled": "Leave out cancelled orders",
    "refunds": "Take refunds off revenue",
    "no_vat": "Count revenue without VAT and shipping",
    "people_only": "Leave out staff and bots from visits",
}
MAX_ROWS, MAX_SECONDS = 200, 5

DEFINITIONS = """The shop: Fennel & Flint, an invented online cookware shop selling to Spain (ES), Ireland (IE), Germany (DE) and France
(FR). Data from 2025-01-01 to 2026-11-30. All money is in euros. Dates are the shop's local time, as text: YYYY-MM-DD.

Tables (SQLite):
orders(order_id, day, month, country, customer_id, is_first_order, coupon, revenue, revenue_before_refunds, margin,
       shipping, session_id, channel, campaign, device)
  One row per real order. revenue = goods without VAT or shipping, minus refunds, counted on the day of the order.
  margin = gross margin of the order. is_first_order = 1 for a customer's first order since the data starts, else 0. month = YYYY-MM.
  session_id, channel, campaign and device are NULL for the orders whose visit was not recorded, because the visitor
  refused cookies: about one in four.
order_lines(order_id, day, month, country, product, category, quantity, revenue, revenue_before_refunds, margin)
  One row per product in an order. The money columns are as above.
refunds(order_id, day, month, refunded_day, product, category, amount, reason)
  day and month are those of the order. amount has no VAT.
sessions(session_id, day, month, country, device, channel, campaign, added_to_cart)
  One row per recorded visit by a person who accepted cookies. added_to_cart is 1 or 0.
ad_spend(day, month, channel, campaign, spend, clicks)
tracking_gaps(first_day, last_day, what)
  Days when visits were not recorded. Orders and revenue are complete on those days. It has one row: 2026-03-10 to 2026-03-13,
  when an update of the cookie banner blocked all tracking.

Channels: Organic search, Direct, Paid search, Paid social, Email, Referral. Paid search is Google Ads. Paid social is Meta Ads
(Instagram and Facebook).
Campaigns: brand and pans-generic (Paid search), everyday-pans and spring-knives (Paid social), weekly (Email).

Categories: Boards, Knives, Pans, Pots, Textiles, Tools. Devices: desktop, mobile, tablet. Coupons: HELLO10 (welcome), BF20 (Black
Friday). Reasons for refunds: Arrived late, Changed my mind, Damaged, Not as described.

Definitions:
- Average order value = revenue / orders.
- Conversion rate = orders with a session_id / sessions. Never use orders without a session here.
- Return on ad spend (ROAS) = revenue of the orders that came from a channel or campaign / its spend.
- Refund rate = refunded amount / revenue_before_refunds.
- Gross margin = the margin column: goods without VAT, minus refunds, minus what the shop paid for them. Refunded goods still
  cost the shop their price. It is before advertising.
- A campaign was worth it if the margin of its orders is more than its spend. A ROAS above 1 is not enough.
- Refunds arrive up to 24 days after the order and the data ends on 2026-11-30, so revenue and margin of November 2026 will still
  go down. Say so in assumptions when the question touches that month.
- New customers = orders with is_first_order = 1. Returning customers = customers with an order that is not their first."""


def _tables(on: frozenset[str]) -> str:
    where = ["1"]
    if "no_tests" in on:
        where.append("coalesce(o.coupon, '') <> 'QA-TEST'")
    if "no_cancelled" in on:
        where.append("o.status = 'paid'")
    kept = " AND ".join(where)
    gross = "o.goods_total" if "no_vat" in on else "o.grand_total"
    line = "i.line_total" if "no_vat" in on else "i.line_total * (o.goods_total + o.vat) / o.goods_total"
    less = "1" if "refunds" in on else "0"
    back = "x.amount" if "no_vat" in on else "x.amount * (o.goods_total + o.vat) / o.goods_total"
    line_back = "coalesce((SELECT sum({}) FROM raw.raw_refunds x WHERE x.order_id = o.order_id AND x.product_id = i.product_id), 0)"
    margin = f"i.line_total - {less} * {line_back.format('x.amount')} - i.quantity * p.unit_cost"  # VAT is never the shop's money
    people = "WHERE s.traffic_type = 'visitor'" if "people_only" in on else ""
    channel = """CASE WHEN lower({0}.medium) = 'cpc' THEN 'Paid search' WHEN lower({0}.medium) IN ('paid', 'paid_social') THEN 'Paid social'
      WHEN lower({0}.medium) = 'email' THEN 'Email' WHEN {0}.medium = 'organic' THEN 'Organic search'
      WHEN {0}.medium = 'referral' THEN 'Referral' WHEN {0}.medium = '(none)' THEN 'Direct' END"""
    return f"""
CREATE TABLE orders AS SELECT o.order_id, substr(o.placed_at, 1, 10) AS day, substr(o.placed_at, 1, 7) AS month, o.country,
  o.customer_id, row_number() OVER (PARTITION BY o.customer_id ORDER BY o.placed_at, o.order_id) = 1 AS is_first_order,
  o.coupon, round({gross} - {less} * coalesce((SELECT sum({back}) FROM raw.raw_refunds x WHERE x.order_id = o.order_id), 0), 2) AS revenue,
  round({gross}, 2) AS revenue_before_refunds, (SELECT round(sum({margin}), 2) FROM raw.raw_order_items i
    JOIN raw.raw_products p ON p.product_id = i.product_id WHERE i.order_id = o.order_id) AS margin,
  o.shipping, o.session_id, {channel.format('v')} AS channel, v.campaign, v.device
  FROM raw.raw_orders o LEFT JOIN raw.raw_sessions v ON v.session_id = o.session_id WHERE {kept};
CREATE TABLE order_lines AS SELECT o.order_id, substr(o.placed_at, 1, 10) AS day, substr(o.placed_at, 1, 7) AS month, o.country,
  p.name AS product, p.category, i.quantity,
  round({line} - {less} * {line_back.format(back)}, 2) AS revenue, round({line}, 2) AS revenue_before_refunds, round({margin}, 2) AS margin
  FROM raw.raw_order_items i JOIN raw.raw_orders o ON o.order_id = i.order_id JOIN raw.raw_products p ON p.product_id = i.product_id WHERE {kept};
CREATE TABLE refunds AS SELECT x.order_id, substr(o.placed_at, 1, 10) AS day, substr(o.placed_at, 1, 7) AS month,
  substr(x.refunded_at, 1, 10) AS refunded_day, p.name AS product, p.category, round({back}, 2) AS amount, x.reason
  FROM raw.raw_refunds x JOIN raw.raw_orders o ON o.order_id = x.order_id JOIN raw.raw_products p ON p.product_id = x.product_id WHERE {kept};
CREATE TABLE sessions AS SELECT s.session_id, substr(s.started_at, 1, 10) AS day, substr(s.started_at, 1, 7) AS month, s.country,
  s.device, {channel.format('s')} AS channel, s.campaign, s.added_to_cart FROM raw.raw_sessions s {people};
CREATE TABLE ad_spend AS SELECT day, substr(day, 1, 7) AS month,
  CASE platform WHEN 'Google Ads' THEN 'Paid search' ELSE 'Paid social' END AS channel, campaign, spend, clicks FROM raw.raw_ad_spend;
CREATE TABLE tracking_gaps AS SELECT first_day, last_day, what FROM raw.raw_tracking_gaps;
"""


class BadQuery(ValueError):
    """The query is not one read of the clean tables, or it took too long."""


def _only_reads(action, first, second, *_):
    if action == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_DENY if first.startswith("sqlite_") else sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_DENY if second == "load_extension" else sqlite3.SQLITE_OK
    return sqlite3.SQLITE_OK if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_RECURSIVE) else sqlite3.SQLITE_DENY


@lru_cache(maxsize=32)  # one for each combination of the five rules
def _clean(on: frozenset[str]) -> tuple[sqlite3.Connection, threading.Lock]:
    """The clean tables for one set of rules, in memory, with the raw data detached."""
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("ATTACH ? AS raw", (str(ready()),))
    db.executescript(_tables(on))
    db.commit()
    db.execute("DETACH raw")
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100_000)  # the time limit cannot stop one call on a huge text
    db.setlimit(sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, 200)
    db.set_authorizer(_only_reads)
    return db, threading.Lock()


def warm() -> None:
    """Build the tables that the first switch needs, so that it does not have to wait."""
    for off in (set(), *({rule} for rule in RULES)):
        _clean(frozenset(set(RULES) - off))


def run(sql: str, on=None) -> dict:
    """Run one SELECT over the clean tables, with every rule on unless told otherwise."""
    db, lock = _clean(frozenset(RULES if on is None else on))
    with lock:
        until = time.monotonic() + MAX_SECONDS
        db.set_progress_handler(lambda: time.monotonic() > until, 10_000)
        try:
            cursor = db.execute(sql)
            rows = cursor.fetchmany(MAX_ROWS + 1)
            names = cursor.description
            cursor.close()
        except (sqlite3.Error, sqlite3.Warning, ValueError) as error:
            raise BadQuery("It took too long." if str(error) == "interrupted" else str(error)) from error
    if names is None:
        raise BadQuery("This is not a question to the data.")
    return {"columns": [c[0] for c in names], "rows": [list(r) for r in rows[:MAX_ROWS]], "cut": len(rows) > MAX_ROWS}
