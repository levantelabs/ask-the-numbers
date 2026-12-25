# Ask the Numbers

Ask a shop's analytics in plain English and get an answer, a chart and the query behind it. **Then switch off one rule, such as "take refunds off revenue", and watch "not worth it" become "worth it".**

Claude writes the query and a sentence with blanks. It never sees the result: code runs the query and fills in the figures. I built it with Claude Code to show that, in "chat with your data", what a number means matters more than which model you use.

**[▶ Try it in your browser](https://levantelabs.github.io/ask-the-numbers/)**, with nothing to install.

**[Run it yourself](#try-it) · [Does it work?](#does-it-work) · [How it works](#how-it-works) · [Limits](#limits)**

![The top three products of 2026. With test orders counted, a copper saucepan jumps to first place. Then an advertising campaign that was not worth it becomes worth it when refunds are ignored, the monthly revenue line drifts away from the agreed one, and a question about days without tracking gets the answer that the data cannot say](docs/img/switch.gif)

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

- **Was the campaign worth it?** Not after refunds. Ignore them, and the same query says yes.
- **Did revenue grow?** By 3.1% between the third quarters of 2025 and 2026. Count the team's own test orders and it is 15.5%.
- **What was the conversion rate from 10 to 13 March?** The data cannot say: visits were not recorded on those days.
- **In the terminal:** `ask --without refunds "What's our average order value this year, 2026?"`

To ask your own questions, set `ANTHROPIC_API_KEY`. To run the tests, `pip install -e '.[dev]'` and `pytest`.

## Does it work?

First, how much depends on the model? The same 37 questions, to three models, with the data described in two ways:

| | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| **Tables and columns only:** right, of 29 | 14 | 14 | 14 |
| **The same, plus one page of definitions:** right, of 29 | 29 | 29 | 29 |
| Admits that the data cannot answer, of 8, both ways | 8 | 8 | 8 |

**All three missed the same 15 questions because of one rule nobody had told them:** this shop counts revenue after refunds. It is one gap that touches 15 answers, not 15 different mistakes. The queries ran and the answers looked right. A larger model did not get more of them right; a page of text did.

The app goes further: code applies the rules first, and Claude queries clean tables. That is what makes the switches possible. The final version, on every question:

| The app | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Right, of 46 | 46 | 46 | 46 |
| Admits that the data cannot answer, of 15 | 15 | 15 | 15 |

Perfect scores deserve suspicion, so here is how they came about:

- **It took three rounds.** At first the clean tables did worse than the page of text: I had not told Claude which days had no tracking, and all three models gave a conversion rate for them. An outside review then found two switches that broke a ratio. I fixed the causes and measured again.
- **Only the last 12 questions were new to the final version.** Their key was sealed until the models had answered. All 12 were right for the three models.
- **Strict marking gives 43, 42 and 45 of 46.** The rest gave a full ranking when asked for the first, or two years side by side. The figures were right, so I count them.
- **It is too easy to rank the models.** All it says is that the cheapest one is enough here.

**What the numbers do not show.** Claude wrote the shop, the questions and the right answers, as it wrote the tool, so they could share a blind spot. It is one invented shop. The models answered in Claude Code sessions, all questions in one go, with the app's instructions; the app's own calls to Claude have only been tested with stand-ins.

[Every question, every answer and what went wrong on the way →](evals/README.md)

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

- **The five cleaning rules live in code, once.** "Without VAT", "after refunds" or "people only" are [a few lines each](ask/layer.py), and not something every query has to remember. A switch changes them under a query already written, with no model involved.
- **Figures and verdicts come from the query.** Claude writes "The campaign was {verdict}" and the query decides it. If it types a figure in digits, or one of the commonest words such as "rose" or "worth it", the sentence is not shown.
- **Queries can only read.** They run on a copy in memory that does not contain the raw tables, with limits on time and size. SQLite itself refuses anything but a read.
- **"Not in the data" is an answer.** The form has a place for it, so the model has no reason to answer a nearby question.

Python, SQLite, FastAPI and the Claude API with structured outputs. No framework around the model.

## Limits

- Right figures do not make a right question. If Claude reads the question differently from you, only its assumptions and the query will tell you, so both are on the page.
- The definitions are this shop's. Writing your own is the real work.
- The check on the sentence is a list, not a proof. A result typed in unusual words, or a constant inside the query, would get through.
- Refunds take up to 24 days to arrive, so November 2026 looks better than it will end up.
- Ratios such as conversion rate are defined in text, and Claude builds them in each query.
- Each question stands alone: there are no follow-ups.
- The saved questions were picked among those measured, because they show the switches well.
- The whole shop fits in memory. A real warehouse would need these rules as views in the warehouse itself.
- Tested on Linux with Python 3.13.

## License

[MIT](LICENSE). The data is invented. Details in [CREDITS.md](CREDITS.md).
