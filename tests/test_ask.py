import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from ask import web
from ask.answer import NoAnswer, Plan, ask, carry_out, fill, show, typed_figures
from ask.layer import DEFINITIONS, RULES, BadQuery, run
from ask.shop import build, ready
from evals.raw import run_raw
from evals.run import matches, questions

client = TestClient(web.app, base_url="http://127.0.0.1")


def plan(**changes):
    return Plan(**{"status": "answered", "sql": "SELECT count(*) AS orders FROM orders", "sentence": "We had {orders} orders.",
                   "chart": "none", "assumptions": [], "missing": "", **changes})


def fake(*plans):
    sent, replies = [], iter(plans)

    def parse(**call):
        sent.append(call)
        reply = next(replies)
        return SimpleNamespace(stop_reason="end_turn" if reply else "max_tokens", parsed_output=reply)
    return SimpleNamespace(messages=SimpleNamespace(parse=parse), sent=sent)


def one(sql, on=None):
    return run(sql, on)["rows"][0][0]


# The clean layer

def test_clean_revenue_is_the_raw_one_with_the_rules_applied():
    raw = run_raw("""SELECT sum(goods_total) - (SELECT sum(r.amount) FROM raw_refunds r JOIN raw_orders o USING (order_id)
      WHERE o.status = 'paid' AND coalesce(o.coupon, '') <> 'QA-TEST') FROM raw_orders WHERE status = 'paid' AND coalesce(coupon, '') <> 'QA-TEST'""")
    assert one("SELECT sum(revenue) FROM orders") == pytest.approx(raw["rows"][0][0], abs=1)
    assert one("SELECT sum(revenue) FROM order_lines") == pytest.approx(one("SELECT sum(revenue) FROM orders"), abs=1)


def test_a_switch_does_not_break_a_ratio():
    rate = "SELECT 100.0 * (SELECT sum(amount) FROM refunds) / sum(revenue_before_refunds) FROM order_lines"
    assert one(rate) == pytest.approx(one(rate, set(RULES) - {"refunds"})) == pytest.approx(one(rate, set(RULES) - {"no_vat"}), abs=.05)
    margin = "SELECT sum(margin) FROM orders"  # VAT is never profit
    assert one(margin) == pytest.approx(one(margin, set(RULES) - {"no_vat"})) == pytest.approx(one("SELECT sum(margin) FROM order_lines"))


def test_every_rule_changes_something():
    figures = "SELECT (SELECT sum(revenue) FROM orders), (SELECT count(*) FROM sessions), (SELECT count(*) FROM orders)"
    for rule in RULES:
        assert run(figures, set(RULES) - {rule})["rows"] != run(figures)["rows"], rule


def test_the_definitions_give_the_real_gap():
    first, last = run("SELECT first_day, last_day FROM tracking_gaps")["rows"][0]
    assert f"{first} to {last}" in DEFINITIONS
    assert one(f"SELECT count(*) FROM sessions WHERE day BETWEEN '{first}' AND '{last}'") == 0


@pytest.mark.parametrize("sql", [
    "SELECT * FROM raw_orders", "SELECT * FROM raw.raw_orders", "DELETE FROM orders", "DROP TABLE orders", "UPDATE orders SET revenue = 0",
    "INSERT INTO ad_spend VALUES (1,1,1,1,1,1)", "ATTACH 'x.db' AS x", "PRAGMA table_info(orders)", "SELECT 1; SELECT 2", "",
    "SELECT * FROM sqlite_master", "SELECT load_extension('x')", "CREATE TEMP TABLE t AS SELECT 1", "SELECT zeroblob(900000000)", "SELECT hex(zeroblob(49000)) LIKE '%' || substr(hex(zeroblob(25000)), 1, 49000) || '1'",
    "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r) SELECT max(n) FROM r"])
def test_anything_but_a_quick_read_of_the_clean_tables_is_refused(sql, monkeypatch):
    monkeypatch.setattr("ask.layer.MAX_SECONDS", 0.3)
    with pytest.raises(BadQuery):
        run(sql)
    assert one("SELECT count(*) FROM orders") == 5941


def test_long_results_are_cut():
    table = run("SELECT order_id FROM orders")
    assert len(table["rows"]) == 200 and table["cut"]


# The sentence

def test_the_figures_come_from_the_result():
    out = carry_out(plan(sql="SELECT 'ES' AS country, 1234.5 AS revenue_eur, 12.34 AS share_pct", sentence="{country} made {revenue_eur} euros, {share_pct}% of it."), "?")
    assert out["sentence"] == "ES made €1,234, 12.3% of it."
    assert [p["text"] for p in out["parts"] if p["data"]] == ["ES", "€1,234", "12.3%"]


def test_a_figure_typed_by_claude_is_not_shown():
    out = carry_out(plan(sentence="We had 6,000 orders."), "How many orders?")
    assert out["sentence"] == "" and "6,000" in out["warning"]
    assert not typed_figures("Between 24 and 30 November 2026", "What about 24 to 30 November?")


def test_a_verdict_typed_by_claude_is_not_shown():
    for sentence in ("Revenue rose to {orders}.", "It was not worth it: {orders} orders."):
        assert carry_out(plan(sentence=sentence), "?")["warning"].startswith("Claude typed a result itself")


def test_a_blank_without_a_value_is_an_error():
    for blank in ("{sales}", "{orders@2}"):
        with pytest.raises(BadQuery):
            carry_out(plan(sentence=f"We had {blank}."), "?")


def test_an_empty_result_says_so():
    assert carry_out(plan(sql="SELECT day FROM orders WHERE day > '2030'", sentence="{day}"), "?")["warning"] == "The query found nothing."


def test_values_are_written_as_people_do():
    assert [show("a_eur", -1234.6), show("a_eur", 5), show("n", 1000), show("a_x", 2), show("d", "2026-03"), show("d", "2026-03-09"), show("n", None)] == \
        ["-€1,235", "€5.00", "1,000", "2.00", "March 2026", "9 March 2026", "nothing"]


# Asking Claude

def test_claude_gets_the_definitions_and_never_the_raw_tables():
    api = fake(plan())
    _, out = ask("How many orders?", api)
    assert out["sentence"] == "We had 5,941 orders."
    assert DEFINITIONS in api.sent[0]["system"] and "raw_" not in str(api.sent[0])


def test_a_failed_query_gets_one_more_try():
    api = fake(plan(sql="SELECT profit FROM orders"), plan())
    assert ask("How many orders?", api)[1]["sentence"] and "no such column" in str(api.sent[1]["messages"])
    with pytest.raises(NoAnswer):
        ask("?", fake(plan(sql="SELECT x FROM orders"), plan(sql="SELECT x FROM orders")))


def test_a_reply_cut_short_is_not_an_answer():
    with pytest.raises(NoAnswer):
        ask("?", fake(None))


# The page

def test_every_saved_question_works_with_every_switch(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    start = client.get("/api/start").json()
    assert not start["can_ask"] and len(start["saved"]) == 11
    for q in start["saved"]:
        for rules in [list(RULES), []] + [[r for r in RULES if r != off] for off in RULES]:
            a = client.post(f"/api/answer/{q['id']}", json={"rules": rules}).json()
            assert a["missing"] if q["status"] == "not_in_data" else a["sentence"], q
    assert client.post("/api/ask", json={"question": "How many orders?"}).status_code == 403


def test_the_note_beside_a_switch_is_what_you_get_when_you_turn_it():
    before = client.post("/api/answer/s0", json={"rules": list(RULES)}).json()
    assert before["effects"]["no_tests"].startswith("Copper saucepan") and before["effects"]["people_only"] == ""
    after = client.post("/api/answer/s0", json={"rules": [r for r in RULES if r != "no_tests"]}).json()
    assert after["shown"][0] == ["Copper saucepan", "€51,003"] and after["effects"]["no_tests"] == before["agreed_first"]


def test_a_switch_can_turn_a_verdict_around():
    campaign = next(q["id"] for q in client.get("/api/start").json()["saved"] if "worth it" in q["question"])
    before = client.post(f"/api/answer/{campaign}", json={"rules": list(RULES)}).json()
    assert "was not worth it" in before["sentence"] and before["effects"]["refunds"] == "worth it"
    after = client.post(f"/api/answer/{campaign}", json={"rules": [r for r in RULES if r != "refunds"]}).json()
    assert "campaign was worth it" in after["sentence"] and after["agreed_first"] == "not worth it"


def test_a_new_question_is_answered_and_kept(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setattr(web, "ask", lambda q: (plan(), {}))
    which = client.post("/api/ask", json={"question": "How many orders?"}).json()["id"]
    assert client.post(f"/api/answer/{which}", json={"rules": []}).json()["sentence"] == "We had 6,242 orders."


def test_bad_requests_get_a_plain_answer():
    assert client.post("/api/answer/zzz", json={"rules": []}).status_code == 404
    assert isinstance(client.post("/api/ask", json={"question": "x"}).json()["detail"], str)
    assert TestClient(web.app, base_url="http://evil.example").get("/").status_code == 400


# The marking

def test_marking():
    assert matches([["ES", 10.004, "extra"]], [["ES", 10.0041]]) and matches([["Spain", 1.0]], [["ES", 1]])
    assert not matches([["ES", 10.5]], [["ES", 10.0]]) and not matches([["ES", 1], ["FR", 2]], [["ES", 1]])
    side = ["revenue_2026_eur", "revenue_2025_eur"]
    assert matches([[2, 1]], [["2025", 1], ["2026", 2]], side) and not matches([[1, 2]], [["2025", 1], ["2026", 2]], side)


def test_both_answer_keys_agree():
    from pathlib import Path
    second = json.loads((Path(__file__).parents[1] / "evals/second_key.json").read_text())
    for q in questions():
        if "settled" in second[q["id"]]:
            continue
        other = second[q["id"]]["answer"]
        assert (other is None) == (q["answer"] is None) and (other is None or matches(other, q["answer"])), q


def test_the_shop_is_the_same_every_time(tmp_path):
    def summary(path):
        return sqlite3.connect(path).execute("SELECT count(*), round(sum(grand_total), 2), max(customer_id) FROM raw_orders").fetchone()
    assert summary(build(tmp_path / "again.db")) == summary(ready())
