"""Checks for data/external_expenses.csv (extra ML training data)."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from app.models import Category

DATA = Path(__file__).resolve().parents[1] / "data"


def read(name):
    with (DATA / name).open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == ["description", "category"]
        return list(reader)


@pytest.fixture(scope="module")
def rows():
    return read("external_expenses.csv")


def test_every_category_is_valid(rows):
    valid = {c.value for c in Category}
    assert {row["category"] for row in rows} <= valid


def test_every_category_is_present(rows):
    counts = Counter(row["category"] for row in rows)
    for category in Category:
        assert counts[category.value] >= 100, category.value


def test_descriptions_are_filled_in(rows):
    assert all(row["description"].strip() for row in rows)


def test_no_duplicate_descriptions(rows):
    seen = Counter(row["description"].strip().lower() for row in rows)
    assert [d for d, n in seen.items() if n > 1] == []


def test_agrees_with_the_seed_data(rows):
    # A description in both files must have the same category in both.
    seed = {r["description"].lower(): r["category"] for r in read("seed_expenses.csv")}
    conflicts = [
        r["description"]
        for r in rows
        if seed.get(r["description"].lower(), r["category"]) != r["category"]
    ]
    assert conflicts == []
