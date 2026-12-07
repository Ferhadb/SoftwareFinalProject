import threading
import time
from typing import ClassVar

import pytest

from app.ai import ml
from app.ai.ml import (
    EXTERNAL_CSV,
    EXTERNAL_WEIGHT,
    SEED_CSV,
    MLCategorizer,
    build_pipeline,
    load_seed,
    load_training_data,
    normalize,
)
from app.core.monads import Maybe
from app.models import Category

ROWS = [
    ("Bravo supermarket", Category.FOOD),
    ("Araz supermarket", Category.FOOD),
    ("Bravo groceries", Category.FOOD),
    ("Grocery store", Category.FOOD),
    ("Metro ride", Category.TRANSPORT),
    ("Bus ride", Category.TRANSPORT),
    ("Taxi ride", Category.TRANSPORT),
    ("Metro card top-up", Category.TRANSPORT),
    ("Zeytun pharmacy", Category.HEALTH),
    ("City pharmacy", Category.HEALTH),
    ("Dentist visit", Category.HEALTH),
    ("Pharmacy vitamins", Category.HEALTH),
]


@pytest.fixture
def builds(monkeypatch):
    """Counts how many times a model gets trained."""
    calls = []
    real_build = ml.build_pipeline

    def counting_build():
        calls.append(1)
        return real_build()

    monkeypatch.setattr(ml, "build_pipeline", counting_build)
    return calls


def test_name_is_ml():
    assert MLCategorizer.name == "ml"


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Bravo", Category.FOOD),
        ("supermarket", Category.FOOD),
        ("Metro", Category.TRANSPORT),
        ("taxi ride home", Category.TRANSPORT),
        ("PHARMACY 7673", Category.HEALTH),
    ],
)
def test_predicts_the_category(description, expected):
    result = MLCategorizer(ROWS).categorize(description)
    assert result == Maybe.of(expected)


def test_returns_a_category_not_a_plain_string():
    # Category is a StrEnum, so Category.FOOD == "Food" is True and the test
    # above would pass even if categorize() returned the string. Check the type.
    category = MLCategorizer(ROWS).categorize("Bravo").get_or_else(None)
    assert isinstance(category, Category)


def test_unrelated_text_returns_nothing():
    # "xyz" shares no letter pieces with the training rows, so all three
    # categories are about equally likely (~0.33), which is below 0.5.
    assert MLCategorizer(ROWS).categorize("xyz").is_nothing()


@pytest.mark.parametrize("description", ["", "   "])
def test_empty_description_returns_nothing_without_training(builds, description):
    assert MLCategorizer(ROWS).categorize(description).is_nothing()
    assert builds == []


def test_threshold_can_be_changed():
    assert not MLCategorizer(ROWS, min_confidence=0.0).categorize("xyz").is_nothing()
    assert MLCategorizer(ROWS, min_confidence=1.01).categorize("Bravo").is_nothing()


def test_normalize_lowercases_and_drops_numbers():
    assert normalize("BRAVO 28 MALL").split() == ["bravo", "mall"]
    assert normalize("PHARMACY 8A16").split() == ["pharmacy", "a"]


def test_numbers_do_not_change_the_probabilities():
    model = build_pipeline()
    model.fit([d for d, _ in ROWS], [c.value for _, c in ROWS])
    with_numbers, without_numbers = model.predict_proba(["ZARA 28 MALL", "ZARA MALL"])
    assert list(with_numbers) == list(without_numbers)


def test_does_not_train_when_created(builds):
    MLCategorizer(ROWS)
    assert builds == []


def test_warm_up_trains_so_the_first_prediction_does_not(builds):
    categorizer = MLCategorizer(ROWS)
    categorizer.warm_up()
    assert len(builds) == 1
    categorizer.categorize("Bravo")
    assert len(builds) == 1


def test_trains_once_and_reuses_the_model(builds):
    categorizer = MLCategorizer(ROWS)
    categorizer.categorize("Bravo")
    categorizer.categorize("Metro")
    categorizer.categorize("pharmacy")
    assert len(builds) == 1


def test_simultaneous_first_calls_train_once(monkeypatch):
    calls = []
    real_build = ml.build_pipeline

    def slow_build():
        calls.append(1)
        time.sleep(0.05)  # widen the window in which a second thread could slip in
        return real_build()

    monkeypatch.setattr(ml, "build_pipeline", slow_build)
    categorizer = MLCategorizer(ROWS)
    start = threading.Barrier(8)

    def first_request():
        start.wait()  # all eight threads call categorize() at the same moment
        categorizer.categorize("Bravo")

    threads = [threading.Thread(target=first_request) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(calls) == 1


@pytest.fixture(scope="module")
def default_categorizer():
    # Trains on both CSV files on first use (a few seconds), shared by the tests below.
    return MLCategorizer()


def test_default_model_knows_the_seed_rows(default_categorizer):
    # Rows copied from data/seed_expenses.csv: the model has seen them,
    # so it must be confident about them.
    assert default_categorizer.categorize("Zeytun Pharmacy") == Maybe.of(
        Category.HEALTH
    )
    assert default_categorizer.categorize("NETFLIX.COM") == Maybe.of(
        Category.SUBSCRIPTIONS
    )
    assert default_categorizer.categorize("Bolt") == Maybe.of(Category.TRANSPORT)


def test_default_model_knows_the_external_rows(default_categorizer):
    # US merchants that appear only in data/external_expenses.csv.
    assert default_categorizer.categorize("PLANET FITNESS") == Maybe.of(Category.HEALTH)
    assert default_categorizer.categorize("GREYSTAR RENT PAYMENT") == Maybe.of(
        Category.BILLS
    )


def test_training_data_is_seed_plus_external_with_less_weight():
    seed, external = load_seed(SEED_CSV), load_seed(EXTERNAL_CSV)
    rows, weights = load_training_data()
    assert rows == seed + external
    assert weights == [1.0] * len(seed) + [EXTERNAL_WEIGHT] * len(external)
    assert EXTERNAL_WEIGHT == 0.3


class RecordingPipeline:
    """Stands in for the scikit-learn pipeline and remembers how it was fitted."""

    fitted_with: ClassVar[dict] = {}

    def fit(self, descriptions, labels, **options):
        RecordingPipeline.fitted_with = {"rows": len(descriptions), **options}
        return self


def test_default_model_trains_with_the_weights(monkeypatch):
    monkeypatch.setattr(ml, "build_pipeline", RecordingPipeline)
    monkeypatch.setattr(
        ml,
        "load_training_data",
        lambda: (
            [("Bravo", Category.FOOD), ("CON EDISON", Category.BILLS)],
            [1.0, 0.3],
        ),
    )
    MLCategorizer()._get_model()
    assert RecordingPipeline.fitted_with["logisticregression__sample_weight"] == [
        1.0,
        0.3,
    ]


def test_own_rows_all_count_the_same(monkeypatch):
    monkeypatch.setattr(ml, "build_pipeline", RecordingPipeline)
    MLCategorizer(ROWS)._get_model()
    assert RecordingPipeline.fitted_with["logisticregression__sample_weight"] is None


def test_load_seed_reads_categories(tmp_path):
    csv_file = tmp_path / "seed.csv"
    csv_file.write_text("description,category\nBravo,Food\nBolt,Transport\n")
    assert load_seed(csv_file) == [
        ("Bravo", Category.FOOD),
        ("Bolt", Category.TRANSPORT),
    ]


def test_load_seed_rejects_an_unknown_category(tmp_path):
    csv_file = tmp_path / "seed.csv"
    csv_file.write_text("description,category\nBravo,Groceries\n")
    with pytest.raises(ValueError):
        load_seed(csv_file)
