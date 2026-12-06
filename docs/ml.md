# ML categorizer: evaluation

How well `MLCategorizer` (`app/ai/ml.py`, issue #17) does, why the settings are
what they are, and what the extra public training data changed. All numbers
come from:

```bash
uv run python -m scripts.evaluate_ml            # about five minutes
uv run python -m scripts.evaluate_ml --unknown  # also lists local rows with no known word
```

The script uses a fixed random seed, so it prints the same numbers every run.

## Summary

- The model trains on **417 local expenses** (`data/seed_expenses.csv`) plus
  **9,599 public US bank-statement rows** (`data/external_expenses.csv`, see
  `data/README.md`).
- On local merchants it has never seen, it answers for **41%** of descriptions
  and is right **85%** of the time when it does. The rest go to the next
  strategy in the chain.
- Plain accuracy (always taking its best guess) on unseen local merchants is
  **60.4%** (58.5% before the external data); on unseen US merchants it is
  **82.9%**.
- The TECH_TASK aim of 85% plain accuracy is not reached on local data. Half of
  the local rows are shop names that say nothing about their category; that
  needs local examples or world knowledge (the LLM, #18), not a better model.

## The model

| Part | Setting | Why |
|---|---|---|
| Training data | local rows + external rows, same weight | the external rows teach common words and international merchants |
| Text cleanup | lowercase, numbers removed | numbers are branches and store codes, not categories |
| Features | TF-IDF on character pieces of 2–5 letters inside words | "PHARMACY 7673" shares pieces with "Zeytun Pharmacy"; whole words do worse |
| Classifier | logistic regression, `C=10`, `class_weight="balanced"` | keeps large categories from winning just because they are large |
| Threshold | top probability below **0.7** gives Nothing | at 0.5 the model is right only 76% of the time on local rows |
| Training | on first use, then kept in memory | about 1 s for the import and 3.4 s for training |

## How it is measured

There are two test sets:

- **Local:** the 417 seed rows from Baku card statements, 336 merchants. This
  is what the app's users spend on, so it decides every setting.
- **US:** the 9,599 external rows, 548 merchants.

Every number comes from 5-fold cross-validation: each file is cut into five
parts, and each part is the test set once (an 80/20 split, five times). In each
round the model trains on the four other parts of **both** files, so every row
is predicted exactly once by a model that never saw it.

- **By merchant:** all rows of one merchant stay in the same part, so the test
  merchants are new to the model. The merchant is the first word without
  numbers (`BRAVO 28 MALL` → `bravo`). This is the number to trust.
- **Random:** rows are shuffled. On the US rows this gives 99.6%, because the
  same synthetic merchant lands in training and test; it measures memory, not
  learning.

With 417 local rows, one row is 0.24 points, so differences under about 2
points are noise.

## Results

| Training data | Split | Local accuracy | Local macro-F1 | Local answered at 0.7 | Local right when answered | US accuracy |
|---|---|---|---|---|---|---|
| local only (before) | random | 64.0% | 61.2% | 24.2% | 94.1% | – |
| local only (before) | by merchant | 58.5% | 55.7% | 19.4% | 93.8% | – |
| **local + external** | random | 62.1% | 60.4% | 43.6% | 91.2% | 99.6% |
| **local + external** | **by merchant** | **60.4%** | **59.0%** | **41.0%** | **84.8%** | **82.9%** |

Macro-F1 averages the eight categories equally, so Food (121 of 417 local rows)
cannot hide weak categories.

On local merchants, the external data adds 2 points of accuracy and 3 points of
macro-F1, and at the same threshold the model answers twice as often. It also
makes the model useful outside Baku: 82.9% on US merchants it never saw.

### Why not 85% on local data

Half of the local rows are names: `SARINA`, `Apar`, `Leziz Dad`, `Alchemist`.
Nothing in the letters says shop or restaurant. The external data helps where
the words are common (`fitness`, `rent`, `airlines`), and it raised the number
of local rows that share a word with the training data from 211 to 262. On
those, the model is 74.8% accurate; on the 155 that still share none, 36.1%.
Tuning does not change this: every setting in the tables below lands within a
couple of points.

### Confusion matrix (local rows, by merchant, best guess)

| true \ predicted | Food | Transport | Subscriptions | Shopping | Bills | Health | Entertainment | Other |
|---|---|---|---|---|---|---|---|---|
| **Food** | 87 | 3 | 1 | 16 | 4 | 1 | 2 | 7 |
| **Transport** | 6 | 22 | 1 | 3 | 2 | 0 | 3 | 3 |
| **Subscriptions** | 0 | 5 | 28 | 1 | 0 | 1 | 3 | 2 |
| **Shopping** | 19 | 4 | 1 | 18 | 3 | 3 | 1 | 7 |
| **Bills** | 1 | 2 | 2 | 1 | 31 | 0 | 0 | 3 |
| **Health** | 6 | 0 | 2 | 2 | 3 | 24 | 1 | 2 |
| **Entertainment** | 5 | 3 | 4 | 1 | 2 | 0 | 25 | 0 |
| **Other** | 7 | 0 | 3 | 4 | 4 | 2 | 3 | 17 |

Subscriptions gained the most from the external data (16 → 28 of 40 correct):
`Spotify`, `Adobe`, `Apple.com/bill` appear there in many forms. Shopping and
Food are still confused with each other (35 rows), because both are mostly
local shop names.

## Choices, with the numbers behind them

### Weight of the external rows (by merchant)

| Weight | Threshold | Local accuracy | Local answered | Local right when answered | US accuracy | US answered | US right when answered |
|---|---|---|---|---|---|---|---|
| **1** | 0.5 | 60.4% | 62.4% | 75.8% | 82.9% | 79.9% | 90.5% |
| **1** | **0.7** | **60.4%** | **41.0%** | **84.8%** | **82.9%** | **61.0%** | **93.6%** |
| 0.3 | 0.7 | 62.1% | 34.3% | 91.6% | 81.2% | 43.5% | 92.0% |
| 0.03 | 0.7 | 63.1% | 21.3% | 93.3% | 65.0% | 17.4% | 91.7% |

A low weight (each external row counting as a fraction of a local one) gives
the best local accuracy, but it throws away most of what the external rows
teach: US accuracy falls to 65%. The app is not limited to local merchants, so
the external rows count the same as local ones. The cost is about 3 points of
local accuracy compared with weight 0.03.

### Threshold (by merchant)

| Threshold | Local answered | Local right when answered | Chain accuracy (local) | US answered | US right when answered |
|---|---|---|---|---|---|
| 0.5 | 62.4% | 75.8% | 58.0% | 79.9% | 90.5% |
| 0.6 | 51.3% | 81.8% | 55.6% | 71.4% | 92.0% |
| **0.7** | **41.0%** | **84.8%** | **53.5%** | **61.0%** | **93.6%** |
| 0.8 | 29.7% | 88.7% | 49.6% | 48.3% | 94.5% |

With the external rows the model is more sure of itself, so 0.5 (the TECH_TASK
value) lets through too many wrong local answers. A wrong ML answer stops the
chain before the LLM (#18) can do better, so the threshold goes up to 0.7. A
lower threshold raises today's chain accuracy only because ML then guesses
where the chain would otherwise save `Other`.

### Using only the external data (all local rows as test)

| Training data | Local accuracy | Local macro-F1 | Local right when answered (0.7) |
|---|---|---|---|
| external only | 46.8% | 46.2% | 77.1% |
| local + external (by merchant) | 60.4% | 59.0% | 84.8% |

Without the local rows the model has never seen a Baku brand and guesses with
confidence: `Wolt` → Shopping, `Yango` → Entertainment, `Azercell` →
Subscriptions. Both files are needed.

### Text features and numbers (by merchant)

| Variant (local + external) | Local accuracy | Local macro-F1 | US accuracy |
|---|---|---|---|
| Characters, numbers removed (used) | 60.4% | 59.0% | 82.9% |
| Characters, numbers kept | 60.2% | 58.8% | 82.9% |
| Characters, numbers replaced by `0` | 60.0% | 58.2% | 83.6% |
| Whole words instead of characters | 56.8% | 55.3% | 81.7% |

Removing numbers changes nothing measurable. It is kept because "28" (28 May
metro, 28 Mall) appears in 16 local rows, 14 of them Food, and with numbers kept
the local-only model took `ZARA 28 MALL` for Food. The description saved in the
database keeps its numbers; only the model ignores them.

### C (by merchant)

| C | Local accuracy | Local answered at 0.7 | Local right when answered |
|---|---|---|---|
| 3 | 59.5% | 25.4% | 88.7% |
| **10** | **60.4%** | **41.0%** | **84.8%** |
| 30 | 60.7% | 51.3% | 81.3% |
| 100 | 61.2% | 60.4% | 76.2% |

A larger `C` fits the training rows more closely: the model is sure of itself
more often, and wrong more often. Accuracy barely moves.

### Rules, ML and the chain (local rows, by merchant, threshold 0.7)

| Categorizer | Answers | Right when it answers |
|---|---|---|
| Rules | 28.5% | 93.3% |
| ML | 41.0% | 84.8% |
| Chain: rules → ML → Other | 100% | 53.5% |

In the chain, rules decide 119 rows, ML 113 and the fallback 185 (before the
external data: 119, 83, 215). The rules' keywords were written with the local
CSV in view, so their score is optimistic.

## Would more local data help?

The learning curve keeps all external rows and trains on a share of the local
training merchants (two repeats each):

| Local training data | Local rows | Local accuracy | Local macro-F1 | Local answered at 0.7 | Local right when answered |
|---|---|---|---|---|---|
| 25% | ~83 | 53.4% | 52.0% | 34.3% | 78.7% |
| 50% | ~167 | 57.3% | 55.9% | 35.5% | 79.0% |
| 75% | ~250 | 58.2% | 56.7% | 37.4% | 82.7% |
| 100% | ~334 | 60.4% | 59.0% | 41.0% | 84.8% |

Yes: even with 9,599 external rows, every extra share of local rows still adds
accuracy. Labelling more local expenses is the most direct way to improve the
model. For names no training set will contain, the LLM step (#18) brings general
knowledge of merchants.

## Costs

| | Local only (before) | Local + external |
|---|---|---|
| Training, once per app start | 0.15 s | 3.4 s |
| First ML expense after a restart | ~1.2 s | ~4.4 s (import + training) |
| Peak memory with `CATEGORIZER=chain` | ~172 MB | ~250 MB (Render free: 512 MB) |
| One prediction | ~0.5 ms | ~1.2 ms |
| `external_expenses.csv` | – | 374 KB |

The first ML expense after a restart waits for training; training the model at
startup is a follow-up.

## Limits of this evaluation

- The merchant key is the first word, so `MC DONALDS` and `MCDONALDS` count as
  two merchants. A few rows may still share a merchant across parts, which
  would make the by-merchant score slightly optimistic.
- The US rows are synthetic: merchant lists and statement templates with random
  numbers. Real US statements would score lower than 82.9%.
- 417 local rows is small: treat differences under about 2 points as noise.