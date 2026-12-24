"""Builds the web demo: the same page, with every saved answer under every mix of rules worked out beforehand.

    python -m ask.demo docs
"""
import json
import sys
from itertools import combinations
from pathlib import Path

from .layer import RULES
from .web import HERE, saved, view

SITE = "https://levantelabs.github.io/ask-the-numbers/"
REPO = "https://github.com/levantelabs/ask-the-numbers"


def build(out: Path) -> None:
    mixes = [list(c) for n in range(len(RULES) + 1) for c in combinations(RULES, n)]
    items = saved()
    answers = {f"{name}|{','.join(sorted(mix))}": view(plan, question, mix)
               for name, (question, plan) in items.items() for mix in mixes}
    start = {"can_ask": False, "rules": RULES,
             "saved": [{"id": name, "question": question, "status": plan.status} for name, (question, plan) in items.items()]}
    page = (HERE / "page.html").read_text(encoding="utf-8")
    a, b = page.index("const get = async"), page.index("let start, on, current")
    page = page[:a] + ('const all = fetch("answers.json").then(r => { if (!r.ok) throw new Error("The answers did not load. Try again."); return r.json() });\n'
                       'const get = async (url, body) => { const d = await all; return url === "/api/start" ? d.start : d.answers[url.split("/").pop() + "|" + [...body.rules].sort()] };\n') + page[b:]
    a, b = page.index('$("form").onsubmit'), page.index('get("/api/start")')
    page = page[:a] + page[b:]
    title = "<title>Ask the Numbers</title>"
    about = "Switch off one rule and watch a campaign go from not worth it to worth it. The query never changes."
    page = page.replace(title, title + f'''
<meta name="description" content="{about}">
<meta property="og:title" content="Ask the Numbers">
<meta property="og:description" content="{about}">
<meta property="og:image" content="{SITE}img/page.png">
<meta property="og:url" content="{SITE}">
<meta name="twitter:card" content="summary_large_image">''')
    a, b = page.index("<form>"), page.index("</form>") + len("</form>")
    page = page[:a] + f'<p><a href="{REPO}" style="color:inherit">Ask your own questions: get the code</a></p>' + page[b:]
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page, encoding="utf-8")
    (out / "answers.json").write_text(json.dumps({"start": start, "answers": answers}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out / ".nojekyll").touch()
    print(f"{len(answers)} answers in {out}")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "docs"))
