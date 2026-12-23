"""Build the invented shop: two years of orders, visits, refunds and ad spend, with the usual mess left in.

Everything is made up and comes out the same on every computer. The mess is the point: test orders, cancelled
orders, staff visits, bots, refunds, purchase events fired twice, and four days when tracking was down.
"""
import math
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "shop.db"
START, END = date(2025, 1, 1), date(2026, 11, 30)
GAP = (date(2026, 3, 10), date(2026, 3, 13))
VAT = {"ES": 0.21, "IE": 0.23, "DE": 0.19, "FR": 0.20}

SCHEMA = """
CREATE TABLE raw_products (product_id INTEGER PRIMARY KEY, name TEXT, category TEXT, unit_cost REAL);
CREATE TABLE raw_sessions (session_id INTEGER PRIMARY KEY, visitor_id TEXT, started_at TEXT, country TEXT, device TEXT,
  source TEXT, medium TEXT, campaign TEXT, traffic_type TEXT, added_to_cart INTEGER);
CREATE TABLE raw_orders (order_id INTEGER PRIMARY KEY, session_id INTEGER, customer_id INTEGER, placed_at TEXT, country TEXT,
  status TEXT, coupon TEXT, goods_total REAL, vat REAL, shipping REAL, grand_total REAL);
CREATE TABLE raw_order_items (order_id INTEGER, product_id INTEGER, quantity INTEGER, line_total REAL);
CREATE TABLE raw_refunds (refund_id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER, refunded_at TEXT, amount REAL, reason TEXT);
CREATE TABLE raw_purchase_events (event_id INTEGER PRIMARY KEY, order_id INTEGER, session_id INTEGER, sent_at TEXT, value REAL);
CREATE TABLE raw_ad_spend (day TEXT, platform TEXT, campaign TEXT, spend REAL, clicks INTEGER);
CREATE TABLE raw_tracking_gaps (first_day TEXT, last_day TEXT, what TEXT);
"""

PRODUCTS = [  # name, category, price with VAT, unit cost, weight, refund rate
    ("Carbon steel pan 28 cm", "Pans", 59, 21, 10, .04), ("Carbon steel pan 24 cm", "Pans", 49, 17, 7, .04),
    ("Cast iron casserole", "Pots", 129, 52, 6, .05), ("Stockpot 8 L", "Pots", 79, 31, 3, .05),
    ("Chef's knife 20 cm", "Knives", 89, 30, 8, .19), ("Paring knife", "Knives", 29, 9, 6, .15),
    ("Bread knife", "Knives", 45, 15, 4, .17), ("Whetstone", "Knives", 35, 11, 3, .08),
    ("Oak chopping board", "Boards", 55, 20, 6, .06), ("Olive wood board", "Boards", 69, 30, 3, .06),
    ("Linen apron", "Textiles", 39, 12, 5, .12), ("Tea towels, set of 3", "Textiles", 22, 7, 7, .03),
    ("Copper saucepan", "Pots", 149, 71, 2, .07), ("Mortar and pestle", "Tools", 34, 12, 4, .05),
    ("Kitchen scale", "Tools", 42, 18, 4, .09), ("Wooden spoons, set of 5", "Tools", 19, 5, 7, .02),
]
CHANNELS = [  # source, medium, campaign, weight, order rate
    ("google", "organic", None, 30, .027), ("(direct)", "(none)", None, 20, .031), ("google", "cpc", "brand", 9, .046),
    ("google", "cpc", "pans-generic", 12, .017), ("instagram", "paid", "spring-knives", 0, .014),
    ("ig", "paid_social", "everyday-pans", 8, .012), ("facebook", "paid", "everyday-pans", 6, .013),
    ("newsletter", "email", "weekly", 7, .052), ("Newsletter", "Email", "weekly", 3, .052),
    ("cookblog.example", "referral", None, 5, .022),
]


def build(path: Path = DB) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = path.with_suffix(".tmp")
    fresh.unlink(missing_ok=True)
    db = sqlite3.connect(fresh)
    db.executescript(SCHEMA)
    r = random.Random(20261223)
    db.executemany("INSERT INTO raw_products VALUES (?,?,?,?)",
                   [(i, p[0], p[1], p[3]) for i, p in enumerate(PRODUCTS, 1)])
    sessions, orders, items, refunds, events, spend = [], [], [], [], [], []
    customers: list[tuple[int, str]] = []

    def stamp(day: date) -> str:
        hour = min(23, max(0, int(r.gauss(16, 4.5))))
        return datetime(day.year, day.month, day.day, hour, r.randrange(60), r.randrange(60)).isoformat(" ")

    def order(day: date, session: int | None, country: str, campaign: str | None = None, at: str | None = None) -> None:
        number, at = len(orders) + 1001, at or stamp(day)
        returning = [c for c in customers[-900:] if c[1] == country] if r.random() < .33 else []
        if returning:
            customer = r.choice(returning)[0]
        else:
            customer = len(customers) + 1
            customers.append((customer, country))
        weights = [p[4] * (4 if campaign == "spring-knives" and p[1] == "Knives" else 1) for p in PRODUCTS]
        black_friday = day.month == 11 and day.day >= 24
        chosen, goods, lines = set(r.choices(range(len(PRODUCTS)), weights, k=r.choice((1, 1, 1, 2, 2, 3)))), 0.0, []
        for n in sorted(chosen):
            quantity = 2 if r.random() < .12 else 1
            price = PRODUCTS[n][2] * (.8 if black_friday else 1) * (1.05 if day.year == 2026 else 1)
            line = round(price * quantity / (1 + VAT[country]), 2)
            goods += line
            lines.append((number, n + 1, quantity, line))
        goods = round(goods, 2)
        shipping = 0.0 if goods > 60 else 4.9
        vat = round(goods * VAT[country], 2)
        dice = r.random()
        status, coupon = ("cancelled" if dice < .045 else "paid"), ("BF20" if black_friday else "HELLO10" if r.random() < .06 else None)
        orders.append((number, session, customer, at, country, status, coupon, goods, vat, shipping, round(goods + vat + shipping, 2)))
        items.extend(lines)
        if session:
            for _ in range(2 if r.random() < .11 else 1):  # the thank-you page fires again when it is reloaded
                events.append((len(events) + 1, number, session, at, round(goods + vat + shipping, 2)))
        if status == "paid":
            for _, product, _, line in lines:
                if r.random() < PRODUCTS[product - 1][5] * (1.6 if campaign == "spring-knives" else 1):
                    back = date.fromisoformat(at[:10]) + timedelta(days=r.randint(4, 24))
                    if back <= END:
                        reason = r.choice(("Changed my mind", "Damaged", "Not as described", "Arrived late"))
                        refunds.append((len(refunds) + 1, number, product, stamp(back), line, reason))

    day = START
    while day <= END:
        season = 1 + .18 * math.cos((day.timetuple().tm_yday - 345) / 365 * 2 * math.pi)
        growth = 1 + .35 * (day - START).days / 700
        rush = 2.4 if day.month == 11 and day.day >= 24 else 1.35 if day.month == 12 and day.day < 20 else 1
        level = 240 * season * growth * rush * (1.12 if day.weekday() >= 5 else 1)
        spring = date(2026, 4, 1) <= day <= date(2026, 6, 15)
        down = GAP[0] <= day <= GAP[1]
        weights = [26 if spring and c[2] == "spring-knives" else c[3] for c in CHANNELS]
        for _ in range(int(r.gauss(level, level * .08))):
            source, medium, campaign, _, rate = r.choices(CHANNELS, weights)[0]
            country = r.choices(("ES", "IE", "DE", "FR"), (46, 24, 18, 12))[0]
            device = r.choices(("mobile", "desktop", "tablet"), (64, 31, 5))[0]
            buys = r.random() < rate * (1.45 if device == "desktop" else .82) * (1.25 if rush > 1.3 else 1)
            at, tracked = stamp(day), r.random() < .74 and not down  # the rest refused cookies, or tracking was down
            session = None
            if tracked:
                session = len(sessions) + 1
                sessions.append((session, f"v{r.randrange(10 ** 9):09d}", at, country, device, source, medium, campaign, "visitor",
                                 int(buys or r.random() < .07)))
            if buys:
                order(day, session, country, campaign, at)
        if not down:
            for _ in range(r.randint(4, 14)):  # staff
                sessions.append((len(sessions) + 1, f"v{r.randrange(40):09d}", stamp(day), "ES", "desktop", "(direct)", "(none)", None,
                                 "internal", int(r.random() < .3)))
            crawl = date(2026, 8, 3) <= day <= date(2026, 8, 16)
            for _ in range(r.randint(260, 380) if crawl else r.randint(0, 12)):  # bots, with one bad fortnight
                sessions.append((len(sessions) + 1, f"b{r.randrange(10 ** 9):09d}", stamp(day), r.choice(("IE", "DE")), "desktop",
                                 "(direct)", "(none)", None, "bot", 0))
        if r.random() < .06:  # somebody tests the checkout with an expensive basket
            number, goods = len(orders) + 1001, round(r.choice((999, 1499, 2499)) / 1.21, 2)
            orders.append((number, None, 0, stamp(day), "ES", "paid", "QA-TEST", goods, round(goods * .21, 2), 0.0, round(goods * 1.21, 2)))
            items.append((number, 13, 10, goods))
        for platform, campaign, base in (("Google Ads", "brand", 5), ("Google Ads", "pans-generic", 13), ("Meta Ads", "everyday-pans", 9),
                                         ("Meta Ads", "spring-knives", 24 if spring else 0)):
            if base:
                cost = round(base * season * growth * r.uniform(.85, 1.15), 2)
                spend.append((day.isoformat(), platform, campaign, cost, int(cost / r.uniform(.35, .6))))
        day += timedelta(days=1)

    for table, rows, width in (("raw_sessions", sessions, 10), ("raw_orders", orders, 11), ("raw_order_items", items, 4),
                               ("raw_refunds", refunds, 6), ("raw_purchase_events", events, 5), ("raw_ad_spend", spend, 5)):
        db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * width)})", rows)
    db.execute("INSERT INTO raw_tracking_gaps VALUES (?,?,?)",
               (GAP[0].isoformat(), GAP[1].isoformat(), "The cookie banner update blocked all tracking: no sessions were recorded."))
    db.executescript("CREATE INDEX o1 ON raw_orders(session_id); CREATE INDEX i1 ON raw_order_items(order_id);"
                     "CREATE INDEX r1 ON raw_refunds(order_id);")
    db.commit()
    db.close()
    fresh.replace(path)
    return path


def ready() -> Path:
    return DB if DB.exists() else build()
