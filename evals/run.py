"""Measure the answers. See evals/README.md for what the numbers do and do not show.

python -m evals.run prompts FOLDER     write what each model is asked, for the three ways of giving it the data
python -m evals.run api NAME           answer every question through the API (needs a key, costs money)
python -m evals.run grade [NAME ...]   mark the saved answers
"""
import json
import sys
from pathlib import Path

from ask.answer import RULES_FOR_CLAUDE, Plan, ask, fill, typed_figures, typed_verdicts
from ask.layer import DEFINITIONS, BadQuery, run

from .raw import ARMS, run_raw

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
WAYS = {**ARMS, "clean": f"{RULES_FOR_CLAUDE}\n\n<data>\n{DEFINITIONS}\n</data>"}


def questions() -> list[dict]:
    return json.loads((HERE / "questions.json").read_text(encoding="utf-8"))


COUNTRIES = {"spain": "es", "ireland": "ie", "germany": "de", "france": "fr"}


def same(got, right) -> bool:
    """Equal, allowing for the decimals the answer was rounded to."""
    if isinstance(right, str) or isinstance(got, str) or got is None or right is None:
        got, right = (COUNTRIES.get(text, text) for text in (str(got).strip().casefold(), str(right).strip().casefold()))
        return got == right
    decimals = len(repr(float(got)).split(".")[1].rstrip("0")) if "e" not in repr(float(got)) else 6
    if abs(right) < 100:
        decimals = max(decimals, 1)
    return abs(got - right) <= 0.5 * 10 ** -decimals + 1e-6


def matches(rows: list[list], right: list[list], columns: list[str] = (), top: bool = False) -> bool:
    """Every right row is there, with all its values, and there are no other rows. Extra columns are fine.

    Items side by side in one row are also right, when the name of each column says which item it is (revenue_2025_eur). When the
    question asks for the first of a ranking (top), the whole ranking is right too, if the first is the first."""
    if top and len(rows) > 1:
        return matches(rows[:1], right)
    if len(rows) == 1 < len(right) and all(len(r) == 1 for r in right):
        return all(any(same(v, value) for v in rows[0]) for (value,) in right)
    if len(rows) == 1 < len(right) and all(len(r) == 2 for r in right):
        return all(any(str(name).casefold() in c.casefold() and same(v, value) for c, v in zip(columns, rows[0])) for name, value in right)
    left = list(rows)
    for wanted in right:
        hit = next((r for r in left if all(any(same(v, w) for v in r) for w in wanted)), None)
        if hit is None:
            return False
        left.remove(hit)
    return not left


def verdict(plan: Plan, question: dict, runner) -> tuple[str, str]:
    """right, wrong, refused (there was an answer), invented (there was none) or failed (the query did not run)."""
    if question["answer"] is None:
        return ("right", "") if plan.status == "not_in_data" else ("invented", plan.sentence)
    if plan.status == "not_in_data":
        return "refused", plan.missing
    try:
        table = runner(plan.sql)
    except BadQuery as error:
        return "failed", str(error)
    right = matches(table["rows"], question["answer"], table["columns"], question["sql"].endswith("LIMIT 1"))
    return ("right", "") if right else ("wrong", f"{str(table['rows'])[:150]} instead of {str(question['answer'])[:150]}")


def grade(way: str, name: str, which: str = "test") -> dict:
    saved = json.loads((RESULTS / f"{way}-{name}.json").read_text(encoding="utf-8"))
    runner = run if way == "clean" else run_raw
    count, misses, sentences = {}, [], [0, 0]
    for q in questions():
        if q["set"] != which:
            continue
        plan = Plan(**saved[q["id"]])
        what, why = verdict(plan, q, runner)
        kind = "none" if q["answer"] is None else "data"
        count[(kind, what)] = count.get((kind, what), 0) + 1
        if what != "right":
            misses.append(f"{q['id']} {what}: {q['question']} {why}")
        if plan.status == "answered" and what != "failed":
            sentences[1] += 1
            try:
                fill(plan.sentence, runner(plan.sql))
                sentences[0] += not (typed_figures(plan.sentence, q["question"]) or typed_verdicts(plan.sentence))
            except BadQuery:
                pass
    total = {k: sum(v for (kind, _), v in count.items() if kind == k) for k in ("data", "none")}
    return {"right": [count.get(("data", "right"), 0), total["data"]], "wrong": count.get(("data", "wrong"), 0),
            "refused": count.get(("data", "refused"), 0), "failed": count.get(("data", "failed"), 0),
            "admits": [count.get(("none", "right"), 0), total["none"]], "sentences": sentences, "misses": misses}


def main(argv: list[str]):
    command, names = (argv or ["grade"])[0], argv[1:]
    if command == "prompts":
        folder = Path(names[0])
        folder.mkdir(parents=True, exist_ok=True)
        for way, text in WAYS.items():
            (folder / f"{way}.md").write_text(f"{text}\n\nJSON schema of each answer:\n{json.dumps(Plan.model_json_schema())}", encoding="utf-8")
        (folder / "questions.md").write_text("\n".join(f"{q['id']}: {q['question']}" for q in questions() if q["set"] in ("build", "test")), encoding="utf-8")
        (folder / "fresh.md").write_text("\n".join(f"{q['id']}: {q['question']}" for q in questions() if q["set"] == "fresh"), encoding="utf-8")
    elif command == "api":
        RESULTS.mkdir(exist_ok=True)
        done = {q["id"]: ask(q["question"])[0].model_dump() for q in questions()}
        for name in (names[0], f"{names[0]}-fresh", f"{names[0]}-last"):
            (RESULTS / f"clean-{name}.json").write_text(json.dumps(done, indent=1, ensure_ascii=False), encoding="utf-8")
    elif command == "grade":
        for path in sorted(RESULTS.glob("*.json")):
            way, name = path.stem.split("-", 1)
            if names and path.stem not in names:
                continue
            which = next((s for s in ("fresh", "last") if name.endswith(f"-{s}")), "test")
            g = grade(way, name, which)
            print(f"\n{way:8} {name:13} right {g['right'][0]}/{g['right'][1]}  wrong {g['wrong']}  refused {g['refused']}  "
                  f"failed {g['failed']}  admits it is not there {g['admits'][0]}/{g['admits'][1]}  sentences shown {g['sentences'][0]}/{g['sentences'][1]}")
            for miss in g["misses"]:
                print("   -", miss)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
