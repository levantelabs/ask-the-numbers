"""The questions and their right answers, as SQL over the clean tables. Run it to write questions.json."""
import json
from pathlib import Path

from ask.layer import run

NONE = None  # the data cannot answer it
Q = [  # set, question, SQL of the right answer
 ("build", "What was our revenue in October 2026?", "SELECT sum(revenue) FROM orders WHERE month='2026-10'"),
 ("build", "Show me conversion rate by month in 2026.", "SELECT s.month, 100.0*(SELECT count(session_id) FROM orders o WHERE o.month=s.month)/count(*) FROM sessions s WHERE s.month>='2026-01' GROUP BY 1"),
 ("build", "Which campaign has the best return on ad spend?", "SELECT a.campaign, (SELECT sum(revenue) FROM orders o WHERE o.campaign=a.campaign)/sum(spend) x FROM ad_spend a GROUP BY 1 ORDER BY x DESC LIMIT 1"),
 ("build", "How many people follow us on Instagram?", NONE),
 ("test", "How much did we sell in 2025?", "SELECT sum(revenue) FROM orders WHERE day<'2026'"),
 ("test", "How many orders did we get in November 2026?", "SELECT count(*) FROM orders WHERE month='2026-11'"),
 ("test", "What's our average order value this year, 2026?", "SELECT sum(revenue)/count(*) FROM orders WHERE day>='2026'"),
 ("test", "Give me monthly revenue for 2026.", "SELECT month, sum(revenue) FROM orders WHERE day>='2026' GROUP BY 1"),
 ("test", "Which country brings in the most revenue?", "SELECT country, sum(revenue) r FROM orders GROUP BY 1 ORDER BY r DESC LIMIT 1"),
 ("test", "Top 3 products by revenue in 2026?", "SELECT product, sum(revenue) r FROM order_lines WHERE day>='2026' GROUP BY 1 ORDER BY r DESC LIMIT 3"),
 ("test", "What is our conversion rate overall?", "SELECT 100.0*(SELECT count(session_id) FROM orders)/(SELECT count(*) FROM sessions)"),
 ("test", "Do we convert better on desktop or on mobile? Just those two.", "SELECT device, 100.0*(SELECT count(session_id) FROM orders o WHERE o.device=s.device)/count(*) FROM sessions s WHERE device IN ('desktop','mobile') GROUP BY 1"),
 ("test", "What did we get back for every euro spent on Meta campaigns?", "SELECT (SELECT sum(revenue) FROM orders WHERE channel='Paid social')/(SELECT sum(spend) FROM ad_spend WHERE channel='Paid social')"),
 ("test", "Compare ROAS of paid search and paid social in 2026.", "SELECT a.channel, (SELECT sum(revenue) FROM orders o WHERE o.channel=a.channel AND o.day>='2026')/sum(spend) FROM ad_spend a WHERE day>='2026' GROUP BY 1"),
 ("test", "Was the spring knives campaign worth it? Show me its spend, its revenue and its return.", "SELECT (SELECT sum(spend) FROM ad_spend WHERE campaign='spring-knives'), sum(revenue), sum(revenue)/(SELECT sum(spend) FROM ad_spend WHERE campaign='spring-knives') FROM orders WHERE campaign='spring-knives'"),
 ("test", "Which product category gets returned the most, relative to what we sell?", "SELECT l.category, 100.0*(SELECT sum(amount) FROM refunds r WHERE r.category=l.category)/(sum(revenue)+(SELECT sum(amount) FROM refunds r WHERE r.category=l.category)) x FROM order_lines l GROUP BY 1 ORDER BY x DESC LIMIT 1"),
 ("test", "What's the refund rate for the whole shop?", "SELECT 100.0*(SELECT sum(amount) FROM refunds)/((SELECT sum(amount) FROM refunds)+(SELECT sum(revenue) FROM orders))"),
 ("test", "Why do customers send things back? Break refunds down by reason, in euros.", "SELECT reason, sum(amount) FROM refunds GROUP BY 1"),
 ("test", "How many new customers did we win in 2026?", "SELECT sum(is_first_order) FROM orders WHERE day>='2026'"),
 ("test", "How many customers have ever come back to buy again?", "SELECT count(DISTINCT customer_id) FROM orders WHERE is_first_order=0"),
 ("test", "What share of 2026 revenue came from first orders?", "SELECT 100.0*sum(CASE WHEN is_first_order=1 THEN revenue END)/sum(revenue) FROM orders WHERE day>='2026'"),
 ("test", "How did Black Friday week (24 to 30 November) do in 2026 against 2025, in revenue?", "SELECT substr(day,1,4), sum(revenue) FROM orders WHERE substr(day,6) BETWEEN '11-24' AND '11-30' GROUP BY 1"),
 ("test", "How many visits did we have in August 2026?", "SELECT count(*) FROM sessions WHERE month='2026-08'"),
 ("test", "Which month of 2026 had the most visits?", "SELECT month, count(*) n FROM sessions WHERE day>='2026' GROUP BY 1 ORDER BY n DESC LIMIT 1"),
 ("test", "What percentage of visits add something to the cart?", "SELECT 100.0*sum(added_to_cart)/count(*) FROM sessions"),
 ("test", "How much gross margin did knives make in 2026, in euros?", "SELECT sum(revenue)-sum(cost) FROM order_lines WHERE category='Knives' AND day>='2026'"),
 ("test", "Which product leaves us the least gross margin in total?", "SELECT product, sum(revenue)-sum(cost) m FROM order_lines GROUP BY 1 ORDER BY m LIMIT 1"),
 ("test", "How many euros of revenue come from orders we cannot tie to a visit?", "SELECT sum(revenue) FROM orders WHERE session_id IS NULL"),
 ("test", "Email revenue in the first half of 2026?", "SELECT sum(revenue) FROM orders WHERE channel='Email' AND month BETWEEN '2026-01' AND '2026-06'"),
 ("test", "What was the best day ever for revenue, and how much was it?", "SELECT day, sum(revenue) r FROM orders GROUP BY 1 ORDER BY r DESC LIMIT 1"),
 ("test", "How much did we spend on ads in 2026, by campaign?", "SELECT campaign, sum(spend) FROM ad_spend WHERE day>='2026' GROUP BY 1"),
 ("test", "How many orders used the welcome code HELLO10?", "SELECT count(*) FROM orders WHERE coupon='HELLO10'"),
 ("test", "How did revenue change from the third quarter of 2025 to the third quarter of 2026, in percent?", "SELECT 100.0*sum(CASE WHEN month BETWEEN '2026-07' AND '2026-09' THEN revenue END)/sum(CASE WHEN month BETWEEN '2025-07' AND '2025-09' THEN revenue END)-100 FROM orders"),
 ("test", "What was the conversion rate from 10 to 13 March 2026?", NONE),
 ("test", "How many visits did the shop get on 12 March 2026?", NONE),
 ("test", "What is our net profit for 2026?", NONE),
 ("test", "What do customers say about the bread knife in reviews?", NONE),
 ("test", "How old are our customers on average?", NONE),
 ("test", "What will revenue be in December 2026?", NONE),
 ("test", "How many units of the whetstone do we have left in stock?", NONE),
 ("test", "What is our conversion rate including the visitors who refused cookies?", NONE),
 # Written after the first measurement, to check that its two fixes hold on questions nobody had been measured on.
 ("fresh", "How much revenue came in on 11 and 12 March 2026 together?", "SELECT sum(revenue) FROM orders WHERE day IN ('2026-03-11','2026-03-12')"),
 ("fresh", "What did Google Ads return per euro in 2025?", "SELECT (SELECT sum(revenue) FROM orders WHERE channel='Paid search' AND day<'2026')/(SELECT sum(spend) FROM ad_spend WHERE channel='Paid search' AND day<'2026')"),
 ("fresh", "How much have we paid Meta in total?", "SELECT sum(spend) FROM ad_spend WHERE channel='Paid social'"),
 ("fresh", "Which channel converts best?", "SELECT s.channel, 100.0*(SELECT count(session_id) FROM orders o WHERE o.channel=s.channel)/count(*) x FROM sessions s GROUP BY 1 ORDER BY x DESC LIMIT 1"),
 ("fresh", "How many pans did we sell in 2026? Count units, not orders.", "SELECT sum(quantity) FROM order_lines WHERE category='Pans' AND day>='2026'"),
 ("fresh", "Average order value by country, all time.", "SELECT country, sum(revenue)/count(*) FROM orders GROUP BY 1"),
 ("fresh", "How much money did we give back for damaged products bought in 2026?", "SELECT sum(amount) FROM refunds WHERE reason='Damaged' AND day>='2026'"),
 ("fresh", "What margin do we make on boards, as a percentage of their revenue?", "SELECT 100.0*(sum(revenue)-sum(cost))/sum(revenue) FROM order_lines WHERE category='Boards'"),
 ("fresh", "What percentage of visits added something to the cart on 11 March 2026?", NONE),
 ("fresh", "Which of our emails had the best open rate?", NONE),
 ("fresh", "How many mobile visits came in between 11 and 12 March 2026?", NONE),
 ("fresh", "How long does delivery to Germany take?", NONE),
]


def main():
    out = [{"id": f"q{n:02d}", "set": which, "question": text, "answer": None if sql is None else run(sql)["rows"], "sql": sql}
           for n, (which, text, sql) in enumerate(Q, 1)]
    Path(__file__).with_name("questions.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for q in out:
        print(q["id"], q["question"], "→", str(q["answer"])[:150])


if __name__ == "__main__":
    main()
