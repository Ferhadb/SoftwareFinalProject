# ML categorizer: evaluation

How well `MLCategorizer` (`app/ai/ml.py`, issue #17) does, why the settings are
what they are, what the extra public training data (#67) changed, and what the
LLM step (#18) adds to the chain. All numbers come from:

```bash
uv run python -m scripts.evaluate_ml            # about five minutes
uv run python -m scripts.evaluate_ml --unknown  # also lists local rows with no known word
uv run python -m scripts.evaluate_llm           # needs LLM_API_KEY, 417 calls to Gemini
```

`evaluate_ml` uses a fixed random seed, so it prints the same numbers every
run. `evaluate_llm` caches Gemini's answers, so a second run prints the same
numbers; fresh calls can differ by a few rows.

## Summary

- The model trains on **417 local expenses** (`data/seed_expenses.csv`) and
  **9,599 public US bank-statement rows** (`data/external_expenses.csv`, see
  `data/README.md`). A public row counts **0.3** of a local row.
- On local merchants it has not seen in the local data, it answers for **43%**
  of descriptions and is right **88%** of the time when it does. The rest go to
  the next strategy in the chain.
- Plain accuracy (always taking its best guess): **62.6%** on unseen local
  merchants (57.6% before the public data), **57.9%** on unseen US merchants.
- The TECH_TASK aim of 85% plain accuracy is not reached by ML alone. Half of
  the local rows are shop names that say nothing about their category; that
  needs more local examples or world knowledge, not a better model.
- With the LLM as the third step, the full chain rules → ML → LLM → Other is
  right on **85.9%** of local rows (54.0% without it). The LLM is asked only
  about the 188 rows that rules and ML leave open; see
  [With the LLM step](#with-the-llm-step-18).

## The model

| Part | Setting | Why |
|---|---|---|
| Training data | local rows (weight 1) + public rows (weight 0.3) | the public rows teach common words and international merchants without drowning out local patterns |
| Text cleanup | lowercase, numbers removed | numbers are branches and store codes, not categories |
| Features | TF-IDF on character pieces of 2–5 letters inside words | "PHARMACY 7673" shares pieces with "Zeytun Pharmacy"; whole words do worse |
| Classifier | logistic regression, `C=10`, `class_weight="balanced"` | keeps large categories from winning just because they are large |
| Threshold | top probability below **0.6** gives Nothing | at 0.5 the model is right only 83% of the time on local rows |
| Training | on first use, then kept in memory | about 1 s for the import and 3.4 s for training |

## How it is measured

Two test sets:

- **Local:** the 417 seed rows from Baku card statements, 337 merchants. This
  is what the app's users spend on, so it decides every setting.
- **US:** the 9,599 public rows, 539 merchants.

Every number comes from 5-fold cross-validation: each file is cut into five
parts, and each part is the test set once (an 80/20 split, five times). In each
round the model trains on the four other parts of both files.

**By merchant** (the number to trust): all rows of one merchant stay in the same
part, so test merchants are new. The merchant is the first word of the
description after statement prefixes and without numbers: `BRAVO 28 MALL` →
`bravo`, `SUBSCRIPTION PAYMENT: CRUNCH FITNESS` → `crunch`, `SQ *STARBUCKS` →
`starbucks`, `AMZN Mktp` → `amazon`.

The two files are split separately, and 52 merchants appear in both (Amazon,
Uber, Spotify, ...). So in each round:

- local rows of a merchant in the US test part leave training, so the US score
  is measured on merchants the model has never seen;
- public rows of a merchant in the local test part **stay** in training. The
  app always trains on the whole public file, so when a local user types
  "Amazon", the real model has seen Amazon. Leaving them out as well
  ("merchants seen nowhere") gives a stricter number, reported next to the main
  one: 56.1% instead of 62.6%.

**Random** rows are shuffled instead. On the US rows this gives 99.4%, because
the same synthetic merchant lands in training and test: it measures memory, not
learning. Only the by-merchant numbers are used for decisions.

With 417 local rows, one row is 0.24 points, so differences under about 2
points are noise.

## Results

| Training data | Split | Local accuracy | Local macro-F1 | Local answered at 0.6 | Local right when answered | US accuracy |
|---|---|---|---|---|---|---|
| local only (before) | by merchant | 57.6% | 55.3% | 26.4% | 93.6% | – |
| **local + public (0.3)** | **by merchant** | **62.6%** | **61.1%** | **43.2%** | **87.8%** | **57.9%** |
| local + public, strict | by merchant | 56.1% | 53.8% | 34.1% | 86.6% | – |
| local only (before) | random | 64.0% | 61.2% | 33.6% | 92.9% | – |
| local + public (0.3) | random | 63.8% | 62.1% | 49.9% | 89.4% | 99.4% |

Macro-F1 averages the eight categories equally, so Food (121 of 417 local rows)
cannot hide weak categories.

On local merchants, the public data adds 5 points of accuracy and 6 of
macro-F1, and the model answers for 43% of rows instead of 26%, at a slightly
lower 88% right instead of 94%. Most of the gain comes from international
merchants and common words that the public file contains; on merchants that
appear in neither file the model is about as good as before (56.1% against
57.6%).

### Why not 85% on local data

Half of the local rows are names: `SARINA`, `Apar`, `Leziz Dad`, `Alchemist`.
Nothing in the letters says shop or restaurant. With the public data, 260 of
the 417 local rows share a whole word with the training rows; on those the
model is 78.5% accurate, on the other 157 only 36.3%. Tuning does not change
this: every setting in the tables below lands within a few points.

### Confusion matrix (local rows, by merchant, best guess)

| true \ predicted | Food | Transport | Subscriptions | Shopping | Bills | Health | Entertainment | Other |
|---|---|---|---|---|---|---|---|---|
| **Food** | 92 | 5 | 3 | 10 | 5 | 0 | 3 | 3 |
| **Transport** | 3 | 25 | 1 | 3 | 3 | 0 | 1 | 4 |
| **Subscriptions** | 3 | 4 | 25 | 1 | 0 | 0 | 3 | 4 |
| **Shopping** | 21 | 4 | 0 | 20 | 3 | 4 | 0 | 4 |
| **Bills** | 0 | 0 | 1 | 2 | 33 | 0 | 0 | 4 |
| **Health** | 6 | 0 | 2 | 2 | 5 | 23 | 1 | 1 |
| **Entertainment** | 8 | 2 | 0 | 3 | 1 | 0 | 25 | 1 |
| **Other** | 6 | 1 | 5 | 5 | 3 | 1 | 1 | 18 |

Food and Shopping are still confused with each other (31 rows), because both
are mostly local shop names. Compared with the local-only model, Subscriptions
gained the most (15 → 25 of 40 right), since `Spotify`, `Adobe` and
`Apple.com/bill` appear in the public data in many forms; Food, Transport and
Entertainment gained 4–6 rows each; Shopping (23 → 20) and Bills (35 → 33) lost
a few.

## Choices, with the numbers behind them

### Weight of the public rows (by merchant)

| Weight | Threshold | Local accuracy | Local answered | Local right when answered | US accuracy | US answered | US right when answered |
|---|---|---|---|---|---|---|---|
| 1 | 0.7 | 60.7% | 39.1% | 86.5% | 58.0% | 40.2% | 90.3% |
| **0.3** | **0.6** | **62.6%** | **43.2%** | **87.8%** | **57.9%** | **40.7%** | **90.5%** |
| 0.03 | 0.6 | 65.0% | 28.1% | 94.9% | 55.2% | 24.1% | 96.8% |

The app is not limited to local merchants, so the public rows have to keep
enough weight to help elsewhere. Weight 0.3 with threshold 0.6 is better than
weight 1 with threshold 0.7 on every column: more answers, more often right,
locally and on US rows. A very low weight (0.03) gives the best local accuracy
but answers few rows and loses on US merchants. The full table, with thresholds
0.5–0.7 for each weight, is in the script output.

### Threshold (by merchant)

| Threshold | Local answered | Local right when answered | Chain accuracy (local) | US answered | US right when answered |
|---|---|---|---|---|---|
| 0.5 | 54.4% | 82.8% | 56.8% | 47.7% | 85.5% |
| **0.6** | **43.2%** | **87.8%** | **54.0%** | **40.7%** | **90.5%** |
| 0.7 | 34.1% | 90.1% | 50.6% | 33.3% | 93.2% |

At 0.5 (the TECH_TASK value) about one ML answer in six is wrong on local rows.
A wrong ML answer stops the chain before the LLM (#18) can do better, so the
threshold is 0.6. A lower threshold raises today's chain accuracy only because
ML then guesses where the chain would otherwise save `Other`.

### Using only the public data (all local rows as test)

| Training data | Local accuracy | Local macro-F1 | Local right when answered (0.6) |
|---|---|---|---|
| public only | 46.8% | 46.2% | 69.9% |
| local + public (by merchant) | 62.6% | 61.1% | 87.8% |

Without the local rows the model has never seen a Baku brand and guesses with
confidence: `Wolt` → Shopping, `Yango` → Entertainment, `Azercell` →
Subscriptions. Both files are needed.

### Text features and numbers (by merchant)

| Variant (local + public, weight 0.3) | Local accuracy | Local macro-F1 | US accuracy |
|---|---|---|---|
| Characters, numbers removed (used) | 62.6% | 61.1% | 57.9% |
| Characters, numbers kept | 63.1% | 61.6% | 58.1% |
| Characters, numbers replaced by `0` | 62.8% | 61.4% | 58.3% |
| Whole words instead of characters | 58.0% | 56.9% | 55.3% |

How numbers are handled makes no measurable difference. They are removed
because "28" (28 May metro, 28 Mall) appears in 16 local rows, 14 of them Food,
and with numbers kept the local-only model took `ZARA 28 MALL` for Food. The
description saved in the database keeps its numbers; only the model ignores
them.

### C (by merchant)

| C | Local accuracy | Local answered at 0.6 | Local right when answered |
|---|---|---|---|
| 3 | 62.6% | 24.5% | 90.2% |
| **10** | **62.6%** | **43.2%** | **87.8%** |
| 30 | 62.1% | 53.5% | 83.9% |
| 100 | 62.4% | 61.4% | 80.5% |

A larger `C` fits the training rows more closely: the model is sure of itself
more often, and wrong more often. Accuracy does not move.

### Rules, ML and the chain (local rows, by merchant, threshold 0.6)

| Categorizer | Answers | Right when it answers |
|---|---|---|
| Rules | 28.5% | 93.3% |
| ML | 43.2% | 87.8% |
| Chain: rules → ML → Other | 100% | 54.0% |

In the chain, rules decide 119 rows, ML 110 and the fallback 188. The rules'
keywords were written with the local CSV in view, so their score is
optimistic.

## Would more local data help?

The learning curve keeps all public rows and trains on a share of the local
training merchants (two repeats each):

| Local training data | Local rows | Local accuracy | Local macro-F1 | Local answered at 0.6 | Local right when answered |
|---|---|---|---|---|---|
| 25% | ~83 | 51.8% | 50.1% | 32.9% | 79.9% |
| 50% | ~167 | 57.0% | 55.6% | 36.3% | 82.8% |
| 75% | ~250 | 59.8% | 58.5% | 42.1% | 86.0% |
| 100% | ~334 | 62.6% | 61.1% | 43.2% | 87.8% |

Yes: even with the public data, every extra share of local rows still adds
accuracy. Labelling more local expenses is the most direct way to improve the
model. For names no training set will contain, the LLM step (#18) brings general
knowledge of merchants.

## Costs

| | Local only (before) | Local + public |
|---|---|---|
| Training, once per app start | 0.15 s | 3.4 s |
| First ML expense after a restart | ~1.2 s | ~4.4 s (import + training) |
| Peak memory with `CATEGORIZER=chain` | ~172 MB | ~250 MB (Render free: 512 MB) |
| One prediction | ~0.5 ms | ~1.2 ms |
| `external_expenses.csv` | – | 374 KB |

The first ML expense after a restart waits for training; training the model at
startup is a follow-up.

## With the LLM step (#18)

`scripts/evaluate_llm.py` asks Gemini (`gemini-3.5-flash-lite`, 3 s timeout)
about all 417 local rows, then runs the chain with ML cross-validated by
merchant, as above. The LLM is not trained on our rows, so it needs no split.
Run on 15 December 2026 on the free tier (15 requests a minute, 500 a day).

| Categorizer | Answers | Right when it answers | Accuracy on all rows |
|---|---|---|---|
| Rules | 28.5% | 93.3% | – |
| ML | 43.2% | 87.8% | – |
| LLM alone | 95.7% | 89.7% | 85.9% |
| Chain: rules → ML → Other | 100% | 54.0% | 54.0% |
| **Chain: rules → ML → LLM → Other** | **100%** | **85.9%** | **85.9%** |

In the full chain, rules decide 119 rows, ML 110, the LLM 183 (84.7% right)
and the fallback 5. Macro-F1 of the full chain is 85.8%. The LLM is a little
less accurate in the chain than alone (84.7% against 89.7%) because it gets the
hardest rows: the local names that neither rules nor ML could place.

The chain is as accurate as the LLM alone but sends only 45% of the rows (188) to
Google. Rules and ML answer the rest in about a millisecond, at no cost and
without the text leaving the server.

### Confusion matrix (local rows, full chain)

| true \ predicted | Food | Transport | Subscriptions | Shopping | Bills | Health | Entertainment | Other |
|---|---|---|---|---|---|---|---|---|
| **Food** | 107 | 0 | 1 | 9 | 1 | 0 | 0 | 3 |
| **Transport** | 1 | 35 | 0 | 1 | 0 | 0 | 0 | 3 |
| **Subscriptions** | 0 | 0 | 35 | 2 | 0 | 0 | 2 | 1 |
| **Shopping** | 10 | 0 | 0 | 42 | 0 | 2 | 1 | 1 |
| **Bills** | 0 | 0 | 0 | 0 | 35 | 0 | 0 | 5 |
| **Health** | 0 | 0 | 1 | 0 | 0 | 39 | 0 | 0 |
| **Entertainment** | 1 | 0 | 2 | 0 | 0 | 0 | 37 | 0 |
| **Other** | 2 | 3 | 0 | 3 | 2 | 2 | 0 | 28 |

Every category is now at 70% or more. Food and Shopping are still the main
confusion (19 rows, down from 31): a supermarket sells both, and the seed data
does not always label them the same way. Other is the weakest (28 of 40),
because it is a mix of hotels, haircuts, fees and gifts with no common words.

### Latency and failures

| | Value |
|---|---|
| Median latency | 0.79 s |
| 90th percentile latency | 1.76 s |
| Timed out (3 s) | 17 of 417 (4.1%) |
| HTTP errors | 1 (503) |
| Replies that were not a category | 0 |

A failed call gives Nothing, so the expense is saved as Other and the user can
correct it. Failures are not cached, so the same description is tried again
next time. A longer timeout would save a few rows but make the slowest
expenses wait longer; 3 s stays.

## Limits of this evaluation

- The merchant key is a heuristic: `MC DONALDS` and `MCDONALDS` still count as
  two merchants, and a generic first word (`the`, `new`) can group different
  shops. A few rows may still share a merchant across parts.
- The US rows are synthetic: merchant lists and statement templates with random
  numbers. Real US statements would score differently.
- 417 local rows is small: treat differences under about 2 points as noise.
  The chain's 85.9% has a 95% interval of about ±3.3 points, so it is at the
  85% aim, not safely above it.
- The prompt's category guide (gyms are Health, hotels are Other) was written
  with the seed data's labels in view, like the rules' keywords, so the LLM's
  score on these rows is somewhat optimistic. It was not tuned against
  Gemini's answers: this is the first and only run.
- The free tier allows 500 requests a day for the whole app. The cache (1,000
  descriptions) and the rules and ML steps in front keep real use well under
  that, but a busy day could hit it, and then new descriptions go to Other.
