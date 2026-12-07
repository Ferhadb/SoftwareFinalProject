# Training data

Two files with the same columns, `description,category`:

- `seed_expenses.csv`: 417 local expenses, the training and test set for the
  categorizers
- `external_expenses.csv`: 9,599 public US rows, extra training data for ML

# Seed expenses

`seed_expenses.csv` holds labelled example expenses for the categorizers
(TECH_TASK §7.4, issue #15). Two columns: `description,category`.

| Category | Rows |
|---|---|
| Food | 121 |
| Shopping | 56 |
| Bills | 40 |
| Entertainment | 40 |
| Health | 40 |
| Other | 40 |
| Subscriptions | 40 |
| Transport | 40 |
| **Total** | **417** |

## What the rows are

Merchant names as they appear on card statements (Baku chains such as Bravo,
Araz and Bazarstore, plus international ones) and short typed descriptions such
as "Doctor appointment" or "Water bill". Only the description is kept: no
amounts, dates, card numbers or names.

## Rules for new rows

- The category is one of the eight `Category` values in `app/models`.
- Plain English text in ASCII; local merchants use Latin spelling
  (`Azerishiq`, not the local letters).
- No duplicates, ignoring case.

`tests/test_seed_data.py` checks all of these, plus the TECH_TASK minimums
(at least 200 rows, at least 15 per category).

## Notes for the ML categorizer (#17)

- Food is the largest class (121 of 417), so report macro-F1 next to accuracy.
- Many merchants appear in several variants (`BRAVO`, `BRAVO 28 MALL`, ...).
  Split train and test by merchant, not by row, or the score mostly measures
  memorized names.
- Public datasets are not mixed into this file. They go in
  `external_expenses.csv` (below), so this file stays the local test set.

# External expenses

`external_expenses.csv` is extra training data for the ML categorizer: 9,599
synthetic US bank-statement descriptions in the same two columns. When the
model trains, each of these rows counts 0.3 of a local row (`EXTERNAL_WEIGHT`
in `app/ai/ml.py`; `docs/ml.md` shows why). Settings are chosen mainly on the
local rows above, because that is what the app's users spend on.

| Category | Rows |
|---|---|
| Bills | 1,910 |
| Food | 1,739 |
| Other | 1,447 |
| Shopping | 1,246 |
| Transport | 1,084 |
| Health | 953 |
| Subscriptions | 640 |
| Entertainment | 580 |
| **Total** | **9,599** |

## Source and license

Derived from [DoDataThings/us-bank-transaction-categories](https://huggingface.co/datasets/DoDataThings/us-bank-transaction-categories)
on Hugging Face, file `transactions-synthetic.csv` (version 1: 16,000 rows, 16
categories). The dataset is published under the MIT License, which allows use,
modification and redistribution as long as the copyright and license notice
are kept:

The dataset card names the MIT License but no copyright holder; the dataset is
published by the Hugging Face account DoDataThings. The license text:

> MIT License
>
> Permission is hereby granted, free of charge, to any person obtaining a copy
> of this software and associated documentation files (the "Software"), to deal
> in the Software without restriction, including without limitation the rights
> to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is
> furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in
> all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
> IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
> FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
> AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
> LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
> SOFTWARE.

The descriptions are synthetic: merchant names and US statement formats with
random store numbers, addresses and reference codes. No real account data.

## How it was made

```bash
uv run python -m scripts.prepare_external_data path/to/transactions-synthetic.csv
shasum -a 256 data/external_expenses.csv | cut -c1-16   # 3adb0970b534dcfc
```

The script maps the 16 source categories to our 8, following how
`seed_expenses.csv` labels the same kinds of expenses:

| Source category | Ours |
|---|---|
| Restaurants, Groceries | Food |
| Shopping | Shopping |
| Transportation | Transport |
| Entertainment | Entertainment |
| Subscription | Subscriptions |
| Healthcare | Health |
| Utilities, Insurance | Bills |
| Education, Fees | Other |
| Travel | airlines and car rental → Transport; hotels and booking sites → Other |
| Personal Care | gyms → Health; beauty shops → Shopping; salons and massage → Other |
| Housing | rent, mortgage and loans → Bills; hardware stores → Shopping; repair services → Other |
| Transfer, Income | dropped (not expenses) |

Rows of the three split categories that match no keyword are dropped, not
guessed (none did in version 1). Duplicates that differ only in letter case are
kept once; a description with two different labels is dropped. The script stops
if it is given version 2 of the dataset (68,000 rows, Mortgage and Rent instead
of Housing, `[debit]`/`[credit]` prefixes), which this mapping was not written
for. `tests/test_external_data.py` checks the file and
`tests/test_prepare_external_data.py` checks the mapping.
