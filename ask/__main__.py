"""ask [--port N]                 open the page
ask "your question"            answer in the terminal (a saved question needs no key)
ask --without refunds "..."    answer with one of the rules switched off
"""
import argparse
import os
import sys
import threading
import webbrowser

from .answer import NoAnswer, ask, carry_out, show
from .layer import RULES, BadQuery


def answer(question: str, off: list[str]) -> None:
    from .web import has_key, saved
    known = {q.casefold(): plan for q, plan in saved().values()}
    plan = known.get(question.casefold())
    if plan is None:
        if not has_key():
            raise NoAnswer("A new question needs ANTHROPIC_API_KEY. These do not:\n  " + "\n  ".join(q for q, _ in saved().values()))
        plan, _ = ask(question)
    out = carry_out(plan, question, set(RULES) - set(off))
    if out["status"] == "not_in_data":
        print(f"\nNot in the data. {out['missing']}")
        return
    print(f"\n{out['sentence'] or out['warning']}\n")
    table = [out["table"]["columns"]] + [[show(c, v) for c, v in zip(out["table"]["columns"], r)] for r in out["table"]["rows"]]
    widths = [max(len(r[i]) for r in table) for i in range(len(table[0]))]
    for r in table:
        print("  " + "  ".join(cell.ljust(w) for cell, w in zip(r, widths)).rstrip())
    for text in out["assumptions"]:
        print(f"\n  Assumed{', with every rule on' if off else ''}: {text}", end="")
    for rule in off:
        print(f"\n  Switched off: {RULES[rule].lower()}", end="")
    print(f"\n\n  {out['sql']}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="ask", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question", nargs="*")
    parser.add_argument("--without", action="append", default=[], choices=list(RULES), metavar="RULE", help=", ".join(RULES))
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if args.question:
        import anthropic
        try:
            return answer(" ".join(args.question), args.without)
        except (NoAnswer, BadQuery, anthropic.APIError) as error:
            sys.exit(str(error))
    from .layer import warm
    warm()
    import uvicorn
    url = f"http://127.0.0.1:{args.port}"
    print(f"Open {url}")
    if not os.environ.get("ASK_NO_BROWSER"):
        threading.Timer(1, webbrowser.open, [url]).start()
    uvicorn.run("ask.web:app", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
