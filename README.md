# Ask the Numbers

Ask a shop's analytics in plain English and get an answer, a chart and the query behind it. **Then switch off a rule, such as "leave out test orders", and watch the best-selling product change.**

Claude writes the query. It never sees the result and never writes a figure: code runs the query and fills in the sentence. I built it with Claude Code to show where the mistakes in "chat with your data" really come from.

**[Try it](#try-it) · [Does it work?](#does-it-work) · [How it works](#how-it-works) · [Limits](#limits)**

![The top three products of 2026. When the rule that leaves out test orders is switched off, a copper saucepan jumps to first place. Then yearly growth goes from 3.1% to 15.5% with the same switch, the monthly revenue line drifts away from the agreed one, and a question about days without tracking gets the answer that the data cannot say](docs/img/switch.gif)

## Try it

No key and no account. It comes with an invented cookware shop and 11 questions already asked to Claude Opus 5.6.

```bash
git clone https://github.com/levantelabs/ask-the-numbers.git
cd ask-the-numbers
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
ask
```

It opens at http://127.0.0.1:8000.

- **Did revenue grow?** By 3.1% from one third quarter to the next. Count the team's own test orders and it is 15.5%.
- **What was the conversion rate from 10 to 13 March?** The data cannot say: visits were not recorded on those days.
- **In the terminal:** `ask --without refunds "What's our average order value this year, 2026?"`

To ask your own questions, set `ANTHROPIC_API_KEY`.

## Does it work?

The same 29 questions, with the data given to each model in two ways. The right answers were fixed first, by two separate readings.

| Right answers, of 29 | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Tables and columns only | 14 | 14 | 14 |
| **The same, plus one page of definitions** | **29** | **29** | **29** |

**All three models missed the same 15 questions, for the same reason.** Nobody had told them that this shop counts revenue after refunds. The queries ran and the answers looked right. A larger model did not get more of them right, though Opus did always mention the refunds in its assumptions. A page of text fixed it.

The app goes one step further and gives Claude clean tables, with those rules already applied by code. That is what makes the switches possible:

| The app | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| First try, of 29 | 28 | 28 | 29 |
| First try: admits that the data cannot answer, of 8 | 6 | 6 | 6 |
| After two fixes, both of those | 29 and 8 | 29 and 8 | 29 and 8 |
| New questions, written after the fixes, of 12 | 11 | 12 | 12 |

At first my clean tables did worse than the page of text: I had not told Claude which days had no tracking, so it gave a conversion rate for them. Haiku's last miss was counting a saucepan as a pan.

**What the numbers do not show.** Claude wrote the shop, the questions and the right answers, as it wrote the tool, so they could share a blind spot. It is one invented shop, with one run for each model. The models answered in Claude Code sessions, all questions in one go, with the app's instructions; the app's own calls to Claude have only been tested with stand-ins.

[Every question, every answer and how they were marked →](evals/README.md)

## How it works

```mermaid
flowchart LR
    R[Raw data: test orders,<br>refunds, bots, gaps] --> C[Code applies five rules<br>and builds clean tables]
    Q[Question] --> M[Claude writes a query and<br>a sentence with blanks]
    D[One page of<br>definitions] --> M
    M --> X[Code runs the query<br>on the clean tables]
    C --> X
    X --> A[Code fills in the blanks<br>and draws the chart]
    S[You switch a rule] --> C
```

- **The rules live in one place.** "Without VAT", "after refunds" or "people only" are [a few lines of code](ask/layer.py), and not something each query has to remember. That is why a switch can change them under a query already written, with no model involved.
- **Claude cannot type a figure.** It writes "Revenue was {revenue_eur}". If a figure appears outside a blank and was not in the question, the sentence is not shown.
- **Queries can only read.** They run on a copy in memory that does not contain the raw tables, with a time limit. Anything but a read is refused by SQLite itself.
- **"Not in the data" is an answer.** The form has a place for it, so the model has no reason to answer a nearby question.

Python, SQLite, FastAPI and the Claude API with structured outputs. No framework around the model.

## Limits

- Right figures do not make a right question. If Claude reads the question differently from you, only its assumptions and the query will tell you, so both are on the page.
- The definitions are this shop's. Another one would write its own, and that is the real work.
- Each question stands alone: there are no follow-ups.
- The saved questions were picked among those measured, because they show the switches well.
- The whole shop fits in memory. A real warehouse would need these rules as views in the warehouse itself.
- Tested on Linux with Python 3.13.

## License

[MIT](LICENSE). The data is invented. Details in [CREDITS.md](CREDITS.md).
