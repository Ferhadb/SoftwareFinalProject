# ML categorizer: evaluation

How well `MLCategorizer` (`app/ai/ml.py`, issue #17) does on
`data/seed_expenses.csv`, why the settings are what they are, and whether more
data would help. All numbers come from:

```bash
uv run python -m scripts.evaluate_ml            
uv run python -m scripts.evaluate_ml --unknown
```

The script uses a fixed random seed, so it prints the same numbers every run.

## Summary

- When the model answers, it is right **89%** of the time (rules: 93%).
- It answers for **35%** of descriptions from merchants it has never seen; the
  rest go to the next strategy in the chain.
- Plain accuracy (always taking its best guess) is **58.5%** on unseen merchants
  and **64.0%** on a random split. The TECH_TASK aim of 85% is not reached; the
  reasons are below.
- More data of the same kind helps less and less. Generic and international
  data could add up to about 14 points at best; local shop names need local
  data, the LLM (#18) or users' corrections.

## The model

| Part | Setting | Why |
|---|---|---|
| Text cleanup | lowercase, numbers removed | numbers are branches and store codes, not categories |
| Features | TF-IDF on character pieces of 2–5 letters inside words | "PHARMACY 7673" shares pieces with "Zeytun Pharmacy"; whole words do 9 points worse |
| Classifier | logistic regression, `C=10`, `class_weight="balanced"` | Food has three times more rows than most categories |
| Threshold | top probability below 0.5 gives Nothing | the chain moves on to the next strategy |
| Training | on first use, then kept in memory | about 1 s for the import and 0.15 s for training |

## How it is measured

5-fold cross-validation: the rows are cut into five parts, and each part is the
test set once (an 80/20 split, five times). Every row is predicted exactly once
by a model that never saw it.

- **Random:** rows are shuffled; each part keeps each category's share.
- **By merchant:** all rows of one merchant stay in the same part, so test
  merchants are always new to the model. The merchant is the first word
  without numbers (`BRAVO 28 MALL` → `bravo`), which gives 336 merchants for
  417 rows. Only 47 merchants have more than one row.

With 417 rows, one row is 0.24 points, so differences under about 2 points are
noise.

## Results

| Split | Accuracy | Macro-F1 | Answers at 0.5 | Right when it answers |
|---|---|---|---|---|
| Random | 64.0% | 61.2% | 42.9% | 88.8% |
| By merchant | 58.5% | 55.7% | 35.0% | 89.0% |

Macro-F1 averages the F1 score of the eight categories equally, so Food (121 of
417 rows) cannot hide weak categories.

### Why not 85%

The 85% aim assumed descriptions that repeat their wording. The seed data is
mostly real card-statement names: 336 merchants in 417 rows. Half of the rows
(206) share no whole word with the rows the model trained on (`Karting`,
`SARINA`, `Apar`, `Midjourney`). Those names say nothing about their category
unless you already know the place. On the rows that do share a word the model
is 75.8% accurate; on the rest, 40.8%. The random split barely helps, because
even a random split mostly tests merchants seen only once.

### Confusion matrix (by merchant, best guess)

| true \ predicted | Food | Transport | Subscriptions | Shopping | Bills | Health | Entertainment | Other |
|---|---|---|---|---|---|---|---|---|
| **Food** | 89 | 6 | 4 | 8 | 1 | 2 | 4 | 7 |
| **Transport** | 9 | 19 | 4 | 1 | 2 | 0 | 4 | 1 |
| **Subscriptions** | 9 | 3 | 16 | 2 | 1 | 2 | 2 | 5 |
| **Shopping** | 18 | 3 | 1 | 25 | 4 | 0 | 2 | 3 |
| **Bills** | 0 | 0 | 0 | 0 | 37 | 0 | 1 | 2 |
| **Health** | 3 | 0 | 3 | 4 | 1 | 21 | 1 | 7 |
| **Entertainment** | 5 | 1 | 6 | 4 | 1 | 0 | 21 | 2 |
| **Other** | 5 | 2 | 3 | 5 | 2 | 6 | 1 | 16 |

Bills is the strongest (37 of 40): "bill", "payment", "internet" and the
`Azer…` utilities repeat. The largest mix-up is Shopping taken for Food (18):
both are mostly shop names.

## Choices, with the numbers behind them

### Numbers in descriptions (by merchant)

| Variant | Accuracy | Macro-F1 |
|---|---|---|
| Numbers removed (used) | 58.5% | 55.7% |
| Numbers kept | 58.5% | 55.9% |
| Numbers replaced by `0` | 58.5% | 55.9% |
| Whole words instead of character pieces | 49.4% | 46.8% |

Removing numbers changes nothing measurable. It is kept because "28" (28 May
metro, 28 Mall) appears in 16 rows, 14 of them Food, and with numbers kept the
model takes `ZARA 28 MALL` for Food. The description saved in the database
keeps its numbers; only the model ignores them, so analytics can still tell
branches apart.

### C (by merchant)

| C | Answers at 0.5 | Right when it answers |
|---|---|---|
| 1 | 5.0% | 100.0% |
| 3 | 18.7% | 93.6% |
| **10** | **35.0%** | **89.0%** |
| 30 | 49.9% | 77.9% |
| 100 | 60.4% | 71.8% |

A larger `C` fits the training rows more closely: the model becomes sure of
itself more often, and wrong more often. `C=10` answers a third of the rows at
nearly the rules' precision.

### Threshold (by merchant)

| Threshold | ML answers | Right when it answers | Chain accuracy (rules → ML → Other) |
|---|---|---|---|
| 0.0 | 100.0% | 58.5% | 64.7% |
| 0.3 | 71.0% | 68.9% | 59.0% |
| 0.4 | 50.1% | 78.5% | 53.5% |
| **0.5** | **35.0%** | **89.0%** | **50.4%** |
| 0.6 | 27.1% | 91.2% | 47.2% |
| 0.7 | 19.4% | 93.8% | 43.6% |

A lower threshold raises today's chain accuracy only because ML then guesses
where the chain would otherwise save `Other`. ML is not the last step: the LLM
(#18) comes after it and knows what "Karting" or "Midjourney" is. At 0.5, ML
answers only when it is nearly as reliable as the rules and passes the rest on.

### Rules, ML and the chain on the same rows (by merchant, threshold 0.5)

| Categorizer | Answers | Right when it answers |
|---|---|---|
| Rules | 28.5% | 93.3% |
| ML | 35.0% | 89.0% |
| Chain: rules → ML → Other | 100% | 50.4% |

In the chain, rules decide 119 rows, ML 83 and the fallback 215. The rules'
keywords were written with the whole CSV in view, so their score is
optimistic; ML is always tested on rows it never saw.

## Would more data help?

### More of the same kind

The learning curve trains on a share of each training part (whole merchants at
a time, five repeats) and tests on the full test part.

| Training data | Rows | Accuracy | Macro-F1 | Answers | Right when it answers |
|---|---|---|---|---|---|
| 25% | 82 | 41.0% | 36.7% | 14.0% | 85.5% |
| 50% | 166 | 51.5% | 48.5% | 24.0% | 88.8% |
| 75% | 250 | 55.8% | 53.1% | 31.5% | 87.1% |
| 100% | 334 | 58.5% | 55.7% | 35.0% | 89.0% |

Accuracy still rises, but each doubling adds less (+10.5 points from 82 to 166
rows, +7.0 from 166 to 334). Continuing that trend, about 670 rows of the same
kind would reach roughly 62–64%: helpful, but far from 85%.

### More diverse data (public datasets)

Extra data only helps a row if it teaches the model that row's words. The 206
rows with no known word were sorted by hand (the full lists come from
`--unknown`):

| Kind of row | Rows | Example | Accuracy now | Rules catch | Left for ML |
|---|---|---|---|---|---|
| Ordinary category words | 73 | Karting, Dentist, Car wash, Haircut | 32.9% | 19 | 54 |
| International brands | 66 | Spotify, KFC, Carrefour, Midjourney | 31.8% | 14 | 52 |
| Local or rare names | 67 | SARINA, Apar, Leziz Dad, Aztelekom | 58.2% | 8 | 59 |

- **Ordinary words and international brands** are what public transaction
  datasets contain. If such data taught the model all of them, and those rows
  then scored like rows with a known word (75.8%), ML accuracy would rise from
  58.5% to about **73%**. That is a ceiling: if the new data covered half of
  those words, the gain would be about half, giving roughly **66%**.
- **Local names** stay out of reach of foreign data. They score better than
  expected (58%) because character pieces link `Aztelekom` to `Azercell`, but
  new local shops can only come from local rows, the LLM, or users'
  corrections.

**Conclusion:** public data is worth adding after the feature freeze, mapped
onto the eight categories, licence checked, and with the local rows kept as a
separate test set (see "Later" in `docs/ai-analytics.md`). It cannot reach 85%
on its own. The LLM step (#18) and learning from users' corrections cover what
it cannot.

## Limits of this evaluation

- The merchant key is the first word, so `MC DONALDS` and `MCDONALDS` count as
  two merchants. A few rows may still share a merchant across parts, which
  would make the by-merchant score slightly optimistic.
- The sorting of unknown-word rows into the three kinds is a judgement call;
  the lists are printed so it can be checked.
- 417 rows is small: treat differences under about 2 points as noise.