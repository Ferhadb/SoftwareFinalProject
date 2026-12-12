"""The mapping from the public dataset's 16 categories to our 8."""

import csv

import pytest

from app.models import Category
from scripts import prepare_external_data
from scripts.prepare_external_data import map_category


@pytest.mark.parametrize(
    ("source", "description", "expected"),
    [
        ("Restaurants", "MCDONALD'S #1234", Category.FOOD),
        ("Groceries", "SPROUTS 4966 NEWARK", Category.FOOD),
        ("Utilities", "CON EDISON", Category.BILLS),
        ("Education", "COURSERA*WJ6NIRUCENWI", Category.OTHER),
        ("Fees", "ATM FEE", Category.OTHER),
        # Travel is split: flights and car rental vs. places to stay
        ("Travel", "DELTA AIR LINES", Category.TRANSPORT),
        ("Travel", "HERTZ", Category.TRANSPORT),
        ("Travel", "AIRBNB.COM", Category.OTHER),  # "air" must not match Airbnb
        ("Travel", "HOLIDAY INN", Category.OTHER),
        # Personal Care is split: gyms, beauty shops, salons
        ("Personal Care", "PLANET FITNESS #349", Category.HEALTH),
        ("Personal Care", "SEPHORA", Category.SHOPPING),
        ("Personal Care", "GREAT CLIPS", Category.OTHER),
        ("Personal Care", "BATH & BODY WORKS", Category.SHOPPING),
        ("Personal Care", "Hand & Stone.com", Category.OTHER),
        ("Personal Care", "FANTASTIC SAMS", Category.OTHER),
        # Housing is split: hardware stores, repair services, rent and loans
        ("Housing", "HOME DEPOT #9258", Category.SHOPPING),
        ("Housing", "ROTO-ROOTER", Category.OTHER),
        ("Housing", "GREYSTAR RENT PAYMENT", Category.BILLS),
    ],
)
def test_maps_to_our_categories(source, description, expected):
    assert map_category(source, description) == expected


@pytest.mark.parametrize("source", ["Transfer", "Income"])
def test_drops_rows_that_are_not_expenses(source):
    assert map_category(source, "ZELLE PAYMENT") is None


def test_drops_split_rows_that_match_no_rule():
    assert map_category("Travel", "SOMETHING UNKNOWN") is None


@pytest.mark.parametrize("description", ["HANDYMAN PRO", "STONEWALL SPA", "BATHHOUSE"])
def test_personal_care_rules_need_the_whole_merchant_name(description):
    # Parts of a name ("hand", "stone", "bath") must not be enough.
    assert map_category("Personal Care", description) is None


SOURCE_CATEGORIES = sorted(
    set(prepare_external_data.DIRECT)
    | set(prepare_external_data.SPLIT)
    | prepare_external_data.DROPPED
)


def one_row_per_category():
    return [{"description": "X", "category": c} for c in SOURCE_CATEGORIES]


def test_accepts_the_16_category_version():
    assert len(SOURCE_CATEGORIES) == 16
    prepare_external_data.check_source(one_row_per_category())  # does not exit


def test_rejects_version_2_categories():
    # Version 2 has Mortgage and Rent instead of Housing.
    rows = [r for r in one_row_per_category() if r["category"] != "Housing"]
    rows += [{"description": "X", "category": c} for c in ("Mortgage", "Rent")]
    with pytest.raises(SystemExit, match="not the 16-category version"):
        prepare_external_data.check_source(rows)


def test_rejects_version_2_prefixes():
    rows = one_row_per_category()
    rows[0]["description"] = "[debit] STARBUCKS"
    with pytest.raises(SystemExit, match="version 2"):
        prepare_external_data.check_source(rows)


def test_writes_deduplicated_csv(tmp_path, monkeypatch):
    # This tiny file has only three categories, so skip the version check here.
    monkeypatch.setattr(prepare_external_data, "check_source", lambda rows: None)
    source = tmp_path / "source.csv"
    source.write_text(
        "description,category\n"
        "STARBUCKS,Restaurants\n"
        "starbucks,Restaurants\n"  # same text in other case: kept once
        "AMBIGUOUS,Restaurants\n"
        "ambiguous,Shopping\n"  # same text, two labels: dropped
        "ZELLE PAYMENT,Transfer\n"  # not an expense: dropped
    )
    output = tmp_path / "external.csv"
    monkeypatch.setattr(prepare_external_data, "OUTPUT", output)

    prepare_external_data.main(str(source))

    with output.open(newline="", encoding="utf-8") as f:
        assert list(csv.reader(f)) == [
            ["description", "category"],
            ["STARBUCKS", "Food"],
        ]
