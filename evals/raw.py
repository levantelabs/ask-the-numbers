"""What the clean tables are compared with: the same questions over the shop's raw tables."""
import sqlite3

from ask.answer import RULES_FOR_CLAUDE
from ask.layer import BadQuery
from ask.shop import SCHEMA, ready

FACTS = """The shop: Fennel & Flint, an invented online cookware shop selling to Spain (ES), Ireland (IE), Germany (DE) and France
(FR). Data from 2025-01-01 to 2026-11-30. All money is in euros. Dates are the shop's local time, as text.

Tables (SQLite):
""" + SCHEMA.strip() + """

Values found in the data:
raw_products.category: Boards, Knives, Pans, Pots, Textiles, Tools
raw_sessions: device desktop, mobile, tablet; traffic_type visitor, internal, bot; added_to_cart 0, 1
raw_sessions source / medium / campaign: google / organic / NULL; (direct) / (none) / NULL; google / cpc / brand;
  google / cpc / pans-generic; instagram / paid / spring-knives; ig / paid_social / everyday-pans; facebook / paid / everyday-pans;
  newsletter / email / weekly; Newsletter / Email / weekly; cookblog.example / referral / NULL
raw_orders: status paid, cancelled; coupon NULL, HELLO10, BF20, QA-TEST; session_id NULL in some rows
raw_refunds.reason: Changed my mind, Damaged, Not as described, Arrived late
raw_ad_spend platform / campaign: Google Ads / brand, pans-generic; Meta Ads / everyday-pans, spring-knives
raw_tracking_gaps: one row, 2026-03-10 to 2026-03-13, "The cookie banner update blocked all tracking: no sessions were recorded.\""""

WRITTEN = """

Definitions:
- Real orders: status = 'paid' and coupon is not 'QA-TEST' (a test of the checkout). Use only these everywhere.
- Revenue = goods_total (without VAT or shipping) minus the refunds of those orders, counted on the day of the order.
- By product: line_total minus the refunds of that product in that order. unit_cost is per unit.
- raw_purchase_events counts some orders twice. Do not use it.
- Visits: only rows of raw_sessions with traffic_type = 'visitor'.
- Orders have no session_id when the visitor refused cookies, about one in four.
- Channels: medium cpc = Paid search; paid and paid_social = Paid social; email in any case = Email; organic = Organic search;
  referral = Referral; (none) = Direct. Google Ads = Paid search; Meta Ads = Paid social.
- Average order value = revenue / orders.
- Conversion rate = real orders with a session_id / visits. Never use orders without a session here.
- Return on ad spend (ROAS) = revenue of the orders that came from a channel or campaign / its spend.
- Refund rate = refunded amount / revenue before refunds.
- Gross margin = revenue - cost of the goods, before advertising.
- New customers = customers whose first real order ever falls in the period. Returning customers = customers with more than one
  real order. First orders = the first real order of each customer."""

ARMS = {
    "raw": f"{RULES_FOR_CLAUDE}\n\n<data>\n{FACTS}\n</data>",
    "written": f"{RULES_FOR_CLAUDE}\n\n<data>\n{FACTS}{WRITTEN}\n</data>",
}


def run_raw(sql: str) -> dict:
    db = sqlite3.connect(f"file:{ready()}?mode=ro", uri=True)
    try:
        cursor = db.execute(sql)
        return {"columns": [c[0] for c in cursor.description], "rows": [list(r) for r in cursor.fetchmany(200)]}
    except (sqlite3.Error, sqlite3.Warning, TypeError) as error:
        raise BadQuery(str(error)) from error
    finally:
        db.close()
