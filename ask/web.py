"""The page. The saved questions need nothing; asking a new one needs an Anthropic key."""
import json
import logging
import os
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .answer import NoAnswer, Plan, ask, carry_out, show
from .layer import RULES, BadQuery, run

app = FastAPI(title="Ask the Numbers")
# Without this, a web page could point its own domain at this computer and spend your API credit.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
HERE = Path(__file__).parent
log = logging.getLogger("ask")
asked: OrderedDict[str, tuple[str, Plan]] = OrderedDict()  # the last questions since the server started


@lru_cache
def saved() -> dict[str, tuple[str, Plan]]:
    items = json.loads((HERE / "saved.json").read_text(encoding="utf-8"))
    return {f"s{n}": (item["question"], Plan(**item["plan"])) for n, item in enumerate(items)}


class Switches(BaseModel):
    rules: list[str] = Field(max_length=len(RULES))


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=300)


@app.exception_handler(RequestValidationError)
def not_valid(request, error):
    return JSONResponse({"detail": "Write a question of 3 to 300 characters."}, 422)


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def effects(plan: Plan, on: set[str]) -> dict[str, str]:
    """What each rule does to this answer, with the others left as they are: the headline on the other side of the switch."""
    here, out = run(plan.sql, on), {}
    for rule in RULES:
        there = run(plan.sql, on ^ {rule})
        out[rule] = "" if there["rows"] == here["rows"] else headline(there, here)
    return out


def headline(table: dict, other: dict) -> str:
    """The first row in short: its name and last figure ("Copper saucepan €51,003"), or its verdict if that is what changes."""
    if not table["rows"]:
        return "nothing"
    row = list(zip(table["columns"], table["rows"][0]))
    if other["rows"]:
        verdicts = [v for v, was in list(zip(table["rows"][0], other["rows"][0]))[1:] if isinstance(v, str) and v != was]
        if verdicts:
            return verdicts[0]
    was = dict(zip(other["columns"], other["rows"][0])) if other["rows"] else {}
    numbers = [(c, v) for c, v in row if isinstance(v, (int, float))]
    figures = [show(c, v) for c, v in [n for n in numbers if was.get(n[0]) != n[1]] or numbers]
    names = [show(c, v) for c, v in row if isinstance(v, str)]
    return " ".join(names[:1] + figures[-1:])


def view(plan: Plan, question: str, rules: list[str] | None = None) -> dict:
    on = set(RULES if rules is None else rules) & set(RULES)
    out = carry_out(plan, question, on)
    if out["table"]:
        out["effects"] = effects(plan, on)
        agreed = run(plan.sql)
        out["agreed"] = agreed["rows"]
        out["agreed_names"] = [next((show("", v) for v in row if isinstance(v, str)), "") for row in agreed["rows"]]
        out["shown"] = [[show(c, v) for c, v in zip(out["table"]["columns"], row)] for row in out["table"]["rows"]]
        out["agreed_first"] = headline(agreed, out["table"])
    return out


@app.get("/")
def page():
    return FileResponse(HERE / "page.html")


@app.get("/api/start")
def start():
    return {"can_ask": has_key(), "rules": RULES,
            "saved": [{"id": i, "question": q, "status": p.status} for i, (q, p) in saved().items()]}


@app.post("/api/answer/{which}")
def answer(which: str, body: Switches):
    found = asked.get(which) or saved().get(which)
    if not found:
        raise HTTPException(404, "That question is no longer here. Ask it again.")
    try:
        return view(found[1], found[0], body.rules)
    except BadQuery as error:
        raise HTTPException(422, f"The query does not work with these rules: {error}")


@app.post("/api/ask")
def ask_new(body: Question):
    if not has_key():
        raise HTTPException(403, "Asking something new needs an Anthropic API key. The questions below do not.")
    try:
        plan, _ = ask(body.question)
    except NoAnswer as error:
        raise HTTPException(502, str(error))
    except anthropic.AuthenticationError:
        raise HTTPException(502, "Anthropic did not accept the key.")
    except anthropic.APIError as error:
        log.warning("Claude call failed: %s", error)
        raise HTTPException(502, "Claude could not be reached. Try again.")
    name = f"n{int(next(reversed(asked), 'n0')[1:]) + 1}"
    asked[name] = (body.question, plan)
    if len(asked) > 50:
        asked.popitem(last=False)
    return {"id": name, "question": body.question, "status": plan.status}
