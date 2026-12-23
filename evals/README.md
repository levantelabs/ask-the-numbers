# How the answers are measured

Run `python -m evals.run grade` to mark the saved answers again. It needs no key.

## The questions

53 questions in `questions.json`, written by `build_questions.py` together with the query that gives each right answer.

| Set | With an answer | Not in the data | Used for |
|---|---|---|---|
| build | 3 | 1 | Building the tool. Never counted. |
| test | 29 | 8 | The main measurement |
| fresh | 8 | 4 | Written after the first measurement, to check its two fixes |

**The right answers were fixed twice.** The first key queries the clean tables. A second one was worked out from the raw tables
by a separate session of Claude Opus that had not seen the first (`second_key.json`). All 53 agree. The questions, the key, the
prompts and the marking were committed before the first measurement.

## Three ways of giving the data to the model

| Way | The model gets |
|---|---|
| `raw` | The raw tables, with their columns and the values found in them |
| `written` | The same, plus one page of definitions |
| `clean` | Clean tables with the definitions already applied, plus the definitions that a query still needs |

The definitions follow common practice in web analytics, but another shop could choose others. A model that is not told them
cannot know them. That is the point of the comparison, and also why the `raw` column says nothing about how clever a model is.

## Marking

Code runs the query and compares the rows with the key. Every right row must be there with its values, and no others. Extra
columns are fine. A figure counts as equal if it matches to the decimals it was rounded to, and never coarser than one decimal
below 100. A question with no answer is right only if the model says so.

## What happened, in order

**First measurement**, 37 test questions:

| | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| `raw`: right, of 29 | 14 | 14 | 14 |
| `written`: right, of 29 | 29 | 29 | 29 |
| `clean`: right, of 29 | 28 | 28 | 29 |
| `raw` and `written`: says it is not in the data, of 8 | 8 | 8 | 8 |
| `clean`: says it is not in the data, of 8 | 6 | 6 | 6 |

**The marking was then made fairer in two ways.** It had refused "Spain" where the key says "ES", and two years side by side in
one row where the key has two rows. As first marked, `clean` Haiku had 27 and `written` Sonnet and Opus had 28 each. No `raw`
result changed.

**All the `raw` misses have the same cause.** The 15 are the same for the three models: revenue before refunds. The models left
out cancelled and test orders by themselves, because the values in the tables give them away. Opus listed the refunds among its
assumptions in all 15, Sonnet in 7 and Haiku in 5.

**The clean tables lost to a page of text, and that was a fault of mine.** Their description did not say which days the tracking
was down, so the models answered with a conversion rate for days without visits. It did not say either that paid social is Meta.
Two lines fixed both.

**Second measurement**, `clean` only, after the fix. The 37 questions had been seen by then; the 12 fresh ones had not.

| | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Test questions right, of 29 | 29 | 29 | 29 |
| Test: says it is not in the data, of 8 | 8 | 8 | 8 |
| Fresh questions right, of 8 | 7 | 8 | 8 |
| Fresh: says it is not in the data, of 4 | 4 | 4 | 4 |

Haiku's miss: asked how many pans were sold, it searched for "pan" in the product names and counted a saucepan, which belongs to
Pots.

**Sentences.** In the second measurement no model typed a figure itself in any of the 111 sentences, and every blank had a value.

## What this does not show

- Claude wrote the shop, the questions, both keys and the tool. They could share a blind spot.
- The answers were written in Claude Code sessions, all the questions of a set in one go, with the app's instructions. The app
  asks one question per call, and its own calls to Claude have only been tested with stand-ins.
- Those sessions were told to open only their two files, and the key was on the same disk. Nothing proves that they did not look.
  The `raw` sessions could have looked too, and got half of the questions wrong.
- One shop, one database, one run for each model. Questions in English.
