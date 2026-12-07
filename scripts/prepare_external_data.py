"""Turn the public US bank-transaction dataset into extra training rows.

Source: DoDataThings/us-bank-transaction-categories on Hugging Face (MIT License),
file transactions-synthetic.csv: 16,000 synthetic descriptions in US bank
statement format, 16 categories x 1,000.

Download it, then run from the repository root:

    uv run python -m scripts.prepare_external_data path/to/transactions-synthetic.csv

Writes data/external_expenses.csv (description,category) with our eight
categories. The mapping follows how data/seed_expenses.csv already labels the
same kinds of expenses. Three source categories mix several of ours, so they
are split by keyword; rows that match no keyword are dropped, not guessed.
"""

import csv
import re
import sys
from collections import Counter
from pathlib import Path

from app.models import Category

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "external_expenses.csv"

# Source categories that map to one of ours.
DIRECT = {
    "Restaurants": Category.FOOD,
    "Groceries": Category.FOOD,
    "Shopping": Category.SHOPPING,
    "Transportation": Category.TRANSPORT,
    "Entertainment": Category.ENTERTAINMENT,
    "Subscription": Category.SUBSCRIPTIONS,
    "Healthcare": Category.HEALTH,
    "Utilities": Category.BILLS,  # seed: Azerishiq, Azersu, Internet bill
    "Insurance": Category.BILLS,  # seed: Car insurance, Health insurance
    "Education": Category.OTHER,  # seed: University tuition, English course
    "Fees": Category.OTHER,  # seed: Bank service fee, State fee
}

# Not expenses, or not in our app.
DROPPED = {"Transfer", "Income"}


def pattern(*words: str) -> re.Pattern[str]:
    return re.compile("|".join(words), re.IGNORECASE)


# Source categories that mix several of ours: first matching rule wins.
SPLIT = {
    "Travel": [
        # seed: AZAL flight ticket, LOT, SNCF are Transport
        (pattern("airline", r"\bair\b", "jetblue"), Category.TRANSPORT),
        (
            pattern(
                "dollar rent",
                "national car",
                "enterprise",
                "avis",
                "budget",
                "hertz",
                "turo",
            ),
            Category.TRANSPORT,
        ),
        # seed: Booking.com hotel, Airbnb, Hostel are Other
        (
            pattern(
                r"\binn\b",
                "hyatt",
                "marriott",
                "hilton",
                "wyndham",
                "radisson",
                "courtyard",
                "doubletree",
                "best western",
                "booking",
                "airbnb",
                "vrbo",
                "expedia",
                "priceline",
                "kayak",
                "hotwire",
                "travelocity",
                "tripadvisor",
            ),
            Category.OTHER,
        ),
    ],
    "Personal Care": [
        # seed: GYM, Fitness club membership are Health
        (
            pattern("fitness", "gym", "ymca", "orangetheory", "equinox", "crossfit"),
            Category.HEALTH,
        ),
        # seed: ADOLINE PERFUMERY is Shopping
        (
            pattern(
                "sally beauty",
                "ulta beauty",
                "sephora",
                "mac cosmetics",
                "bath & body works",
            ),
            Category.SHOPPING,
        ),
        # seed: Haircut, Barbershop, Manicure, RR VIP BEAUTY are Other
        (
            pattern(
                "fantastic sams",
                "great clips",
                "sports clips",
                "supercuts",
                "cost cutters",
                "salon",
                "massage",
                "hand & stone",
            ),
            Category.OTHER,
        ),
    ],
    "Housing": [
        (
            pattern("home depot", "lowe", "ace hardware", "true value", "sherwin"),
            Category.SHOPPING,
        ),
        # seed: Plumber, Electrician are Other
        (pattern("roto", "servpro"), Category.OTHER),
        # seed: Apartment rent, Rent payment are Bills
        (
            pattern(
                "rent",
                "mortgage",
                "principal",
                "loan",
                "pmt",
                "payment",
                "equity res",
                "irvine",
                "lincoln",
                "invitation homes",
                "related cos",
                "jbg",
                "pennymac",
                "cooper",
                "nationstar",
                "wells fargo",
                "us bank",
                "bank of",
            ),
            Category.BILLS,
        ),
    ],
}


def map_category(source: str, description: str) -> Category | None:
    """Our category for one source row, or None if the row is dropped."""
    if source in DIRECT:
        return DIRECT[source]
    for rule, category in SPLIT.get(source, []):
        if rule.search(description):
            return category
    return None  # a dropped category, or a split row that matched no rule


def check_source(source: list[dict[str, str]]) -> None:
    """Stop if the file is not the 16-category version this mapping was written for.

    Version 2 of the dataset (68,000 rows) has Mortgage and Rent instead of
    Housing and puts "[debit]" / "[credit]" in front of every description. Run on
    it, the mapping would silently drop all rent rows.
    """
    found = {row["category"] for row in source}
    expected = set(DIRECT) | set(SPLIT) | DROPPED
    if found != expected:
        sys.exit(
            "unexpected categories: this is not the 16-category version of the "
            f"dataset.\n  missing: {sorted(expected - found)}\n"
            f"  unknown: {sorted(found - expected)}"
        )
    if any(row["description"].startswith(("[debit]", "[credit]")) for row in source):
        sys.exit("descriptions start with [debit]/[credit]: this is version 2")


def main(source_path: str) -> None:
    with open(source_path, newline="", encoding="utf-8") as f:
        source = list(csv.DictReader(f))
    check_source(source)

    # Lowercased text -> (first spelling seen, category). Duplicates often differ
    # only in letter case ("CVS" / "Cvs"), so they count as the same description.
    kept: dict[str, tuple[str, Category]] = {}
    conflicts: set[str] = set()
    dropped = Counter()
    for row in source:
        description = " ".join(row["description"].split())
        category = map_category(row["category"], description)
        if category is None:
            dropped[row["category"]] += 1
            continue
        key = description.lower()
        if key in kept and kept[key][1] != category:
            conflicts.add(key)  # same text, two labels: keep neither
        kept.setdefault(key, (description, category))

    rows = [pair for key, pair in kept.items() if key not in conflicts]
    rows.sort(key=lambda r: (r[1].value, r[0].lower()))
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["description", "category"])
        writer.writerows((d, c.value) for d, c in rows)

    print(f"{len(source)} source rows -> {len(rows)} rows in {OUTPUT.name}")
    print(f"dropped: {dict(dropped)}; same text with two labels: {len(conflicts)}")
    for category, n in Counter(c.value for _, c in rows).most_common():
        print(f"  {category:14} {n}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m scripts.prepare_external_data SOURCE.csv")
    main(sys.argv[1])
