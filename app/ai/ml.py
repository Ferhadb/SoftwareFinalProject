"""ML categorizer: TF-IDF + Logistic Regression (#17).

Trained on data/seed_expenses.csv (local expenses) together with
data/external_expenses.csv (public US bank-statement data, see data/README.md).
"""

import csv
import re
from collections.abc import Sequence
from pathlib import Path
from threading import Lock

from app.core.monads import Maybe
from app.models import Category

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SEED_CSV = DATA_DIR / "seed_expenses.csv"
EXTERNAL_CSV = DATA_DIR / "external_expenses.csv"

# How much one external row counts compared with one local row. At 0.3 the
# public data still teaches international merchants and common words, but no
# longer drowns out the 417 local rows (docs/ml.md, "Weight of the external rows").
EXTERNAL_WEIGHT = 0.3

# Below this top probability the model returns Nothing and the chain moves on.
# 0.6, not 0.5: at 0.5 the model is right only 83% of the time on local
# expenses it never saw, at 0.6 88% (docs/ml.md, "Threshold").
MIN_CONFIDENCE = 0.6

TrainingRows = Sequence[tuple[str, Category]]


def load_seed(path: Path = SEED_CSV) -> list[tuple[str, Category]]:
    """Read (description, category) pairs from a CSV with those two columns."""
    with path.open(newline="", encoding="utf-8") as f:
        return [
            (row["description"], Category(row["category"])) for row in csv.DictReader(f)
        ]


def load_training_data() -> tuple[list[tuple[str, Category]], list[float]]:
    """The default training rows and the weight of each: 1 local, 0.3 external."""
    local, external = load_seed(SEED_CSV), load_seed(EXTERNAL_CSV)
    weights = [1.0] * len(local) + [EXTERNAL_WEIGHT] * len(external)
    return local + external, weights


def normalize(text: str) -> str:
    """Lowercase and drop numbers before the model sees the text.
    Numbers in descriptions are branches, store codes and addresses
    ("BRAVO 28 MALL", "PHARMACY 7673"), not categories. "28" appears mostly in
    Food rows, so a kept number would pull "ZARA 28 MALL" towards Food. The
    stored description keeps its numbers; only the model ignores them.
    """
    return re.sub(r"\d+", " ", text.lower())


def build_pipeline():
    """An untrained TF-IDF + Logistic Regression pipeline.
    scikit-learn is imported here, not at the top of the file: the import takes
    a few seconds, and only the first ML prediction should pay for it.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    return make_pipeline(
        # Pieces of 2-5 letters inside each word, so "PHARMACY 7673" shares
        # features with "Zeytun Pharmacy" even though the full text is new.
        TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            sublinear_tf=True,
            preprocessor=normalize,
        ),
        # Food has three times more rows than most categories; "balanced"
        # stops the model from leaning towards Food just because it is common.
        LogisticRegression(C=10.0, class_weight="balanced", max_iter=1000),
    )


class MLCategorizer:
    name = "ml"

    def __init__(
        self,
        rows: TrainingRows | None = None,
        min_confidence: float = MIN_CONFIDENCE,
    ) -> None:
        # rows=None means both CSV files, read only when the model is first needed.
        # Tests pass a few rows of their own, so they train in milliseconds.
        self._rows = rows
        self._min_confidence = min_confidence
        self._model = None
        self._lock = Lock()

    def _get_model(self):
        """Train on first use, then reuse the same model (lazy-loaded, cached)."""
        if self._model is None:
            # Endpoints run in a thread pool, so two first requests could arrive
            # together. The lock makes sure only one of them trains.
            with self._lock:
                if self._model is None:
                    self._model = self._train()
        return self._model

    def warm_up(self) -> None:
        """Train now instead of on the first prediction (called at app startup)."""
        self._get_model()

    def _train(self):
        if self._rows is not None:
            rows, weights = list(self._rows), None  # every row counts the same
        else:
            rows, weights = load_training_data()
        descriptions = [description for description, _ in rows]
        labels = [category.value for _, category in rows]
        model = build_pipeline()
        model.fit(descriptions, labels, logisticregression__sample_weight=weights)
        return model

    def categorize(self, description: str) -> Maybe[Category]:
        if not description.strip():
            return Maybe.nothing()
        model = self._get_model()
        # One row of probabilities, in the same order as model.classes_.
        probabilities = model.predict_proba([description])[0]
        best = probabilities.argmax()
        if probabilities[best] < self._min_confidence:
            return Maybe.nothing()
        return Maybe.of(Category(model.classes_[best]))
