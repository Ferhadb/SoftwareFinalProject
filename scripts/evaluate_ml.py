"""Evaluate the ML categorizer (#17) and its external training data.

Run from the repository root (takes about five minutes):

    uv run python -m scripts.evaluate_ml            # tables for docs/ml.md
    uv run python -m scripts.evaluate_ml --unknown  # also list local rows with no known word

Not part of the app or the test suite.

Two test sets:

- local: data/seed_expenses.csv, 417 expenses from Baku card statements. This is
  what the app's users actually spend on, so it decides every setting.
- US: data/external_expenses.csv, 9,599 synthetic US bank-statement rows.

Every number comes from 5-fold cross-validation: each file is cut into five
parts, and each part is the test set once (an 80/20 split, five times). In each
round the model trains on the four other parts of both files, so every row is
predicted exactly once by a model that never saw it. Two ways of cutting:

- random: rows are shuffled, keeping each category's share in every part
- by merchant: all rows of one merchant ("BRAVO", "BRAVO 28 MALL", ...) stay in
  the same part, so the test merchants are ones the model never saw
"""

import random
import re
import sys
from collections.abc import Callable

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline, make_pipeline

from app.ai.ml import (
    EXTERNAL_CSV,
    EXTERNAL_WEIGHT,
    MIN_CONFIDENCE,
    SEED_CSV,
    build_pipeline,
    load_seed,
    normalize,
)
from app.ai.rules import RulesCategorizer
from app.models import Category

SEED = 42  # fixed, so every run gives the same numbers
FOLDS = 5


# Bank-statement prefixes that come before the merchant's name, mostly in the
# US rows ("SUBSCRIPTION PAYMENT: CRUNCH FITNESS", "SQ *STARBUCKS").
STATEMENT_PREFIX = re.compile(
    r"^(withdrawal from|paypal inst xfer|preapproved payment bill user payment:|"
    r"subscription payment:|express checkout payment:|buyer payment:|payment to:|"
    r"debit card purchase|pos debit|pos|sq \*|tst\*)\s*",
    re.IGNORECASE,
)
ALIASES = {"amzn": "amazon"}


def merchant_key(description: str) -> str:
    """The merchant's first word, after statement prefixes and without digits.

    "BRAVO 28 MALL" -> "bravo", "SUBSCRIPTION PAYMENT: CRUNCH FITNESS" ->
    "crunch", "Dr Smith Family Medicine" -> "smith", "AMZN Mktp" -> "amazon".
    """
    words = re.findall(r"[a-z]+", STATEMENT_PREFIX.sub("", description.strip()).lower())
    if len(words) > 1 and words[0] == "dr":
        words = words[1:]
    if not words:
        return description.lower()
    return ALIASES.get(words[0], words[0])


def progress(message: str) -> None:
    print(f"... {message}", file=sys.stderr, flush=True)


# --- model variants ----------------------------------------------------------


def keep_numbers(text: str) -> str:
    return text.lower()


def numbers_as_placeholder(text: str) -> str:
    return re.sub(r"\d+", "0", text.lower())


def char_model(preprocessor: Callable[[str], str], c: float = 10.0) -> Pipeline:
    return make_pipeline(
        TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            sublinear_tf=True,
            preprocessor=preprocessor,
        ),
        LogisticRegression(C=c, class_weight="balanced", max_iter=1000),
    )


def word_model() -> Pipeline:
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
        LogisticRegression(C=10.0, class_weight="balanced", max_iter=1000),
    )


VARIANTS: dict[str, Callable[[], Pipeline]] = {
    "production: chars, numbers removed": build_pipeline,
    "chars, numbers kept": lambda: char_model(keep_numbers),
    "chars, numbers -> 0": lambda: char_model(numbers_as_placeholder),
    "words 1-2": word_model,
}


# --- cross-validation --------------------------------------------------------


class Dataset:
    def __init__(self, path):
        rows = load_seed(path)
        self.texts = [description for description, _ in rows]
        self.labels = [category.value for _, category in rows]

    def folds(self, kind: str) -> list[tuple[list[int], list[int]]]:
        if kind == "random":
            splitter = StratifiedKFold(FOLDS, shuffle=True, random_state=SEED)
            return list(splitter.split(self.texts, self.labels))
        groups = [merchant_key(t) for t in self.texts]
        splitter = StratifiedGroupKFold(FOLDS, shuffle=True, random_state=SEED)
        return list(splitter.split(self.texts, self.labels, groups))


def rounds(kind, local, external=None, strict=False):
    """The five (local train, local test, external train, external test) rounds.

    The two files are split separately, so for "by merchant" a merchant in both
    files (Amazon, Uber, Spotify, ...) could be trained on from one file while
    it is tested in the other. Two rules:

    - Always: local rows of a merchant in the US test part leave training, so
      the US score is measured on merchants the model never saw.
    - strict=True: external rows of a merchant in the local test part leave
      training too ("merchants seen nowhere"). By default they stay, because
      the app always trains on the whole public file: when a local user types
      "Amazon", the real model has seen Amazon.
    """
    local_keys = [merchant_key(t) for t in local.texts]
    if external:
        external_keys = [merchant_key(t) for t in external.texts]
        external_folds = external.folds(kind)
    else:
        external_keys, external_folds = [], [([], [])] * FOLDS
    for (l_train, l_test), (e_train, e_test) in zip(
        local.folds(kind), external_folds, strict=True
    ):
        if kind == "by merchant":
            us_tested = {external_keys[i] for i in e_test}
            l_train = [i for i in l_train if local_keys[i] not in us_tested]
            if strict:
                local_tested = {local_keys[i] for i in l_test}
                e_train = [i for i in e_train if external_keys[i] not in local_tested]
        yield list(l_train), list(l_test), list(e_train), list(e_test)


def cross_validate(
    make_model,
    kind,
    local,
    external=None,
    weight=EXTERNAL_WEIGHT,
    local_fraction=1.0,
    rng=None,
    strict=False,
):
    """(best category, probability) for every local row and every external row.

    external=None trains on local rows only. weight is how much one external
    row counts compared with one local row (the app uses EXTERNAL_WEIGHT). local_fraction < 1 keeps only that
    share of the local training merchants (for the learning curve).
    """
    local_predictions = [None] * len(local.texts)
    external_predictions = [None] * len(external.texts) if external else None
    groups = [merchant_key(t) for t in local.texts]

    for l_train, l_test, e_train, e_test in rounds(kind, local, external, strict):
        if local_fraction < 1:
            merchants = sorted({groups[i] for i in l_train})
            keep = set(rng.sample(merchants, round(len(merchants) * local_fraction)))
            l_train = [i for i in l_train if groups[i] in keep]
        texts = [local.texts[i] for i in l_train]
        labels = [local.labels[i] for i in l_train]
        if external:
            texts += [external.texts[i] for i in e_train]
            labels += [external.labels[i] for i in e_train]
        model = make_model()
        weights = [1.0] * len(l_train) + [weight] * len(e_train)
        model.fit(texts, labels, logisticregression__sample_weight=weights)

        targets = [(local, l_test, local_predictions)]
        if external:
            targets.append((external, e_test, external_predictions))
        for data, test, predictions in targets:
            probabilities = model.predict_proba([data.texts[i] for i in test])
            for row, p in zip(test, probabilities, strict=True):
                best = p.argmax()
                predictions[row] = (model.classes_[best], float(p[best]))
    return local_predictions, external_predictions


def scores(predictions, labels, threshold=MIN_CONFIDENCE):
    guesses = [category for category, _ in predictions]
    answered = [i for i, (_, p) in enumerate(predictions) if p >= threshold]
    right_when_answered = sum(guesses[i] == labels[i] for i in answered)
    return {
        "accuracy": accuracy_score(labels, guesses),
        "macro_f1": f1_score(labels, guesses, average="macro"),
        "coverage": len(answered) / len(labels),
        "accuracy_answered": right_when_answered / len(answered) if answered else 0,
    }


def chain_accuracy(predictions, texts, labels, threshold=MIN_CONFIDENCE):
    """rules -> ml -> Other, the way CATEGORIZER=chain behaves (without the LLM)."""
    rules = RulesCategorizer()
    final, decided_by = [], []
    for text, (guess, p) in zip(texts, predictions, strict=True):
        rule = rules.categorize(text)
        if not rule.is_nothing():
            final.append(rule.get_or_else(None).value)
            decided_by.append("rules")
        elif p >= threshold:
            final.append(guess)
            decided_by.append("ml")
        else:
            final.append(Category.OTHER.value)
            decided_by.append("fallback")
    return accuracy_score(labels, final), decided_by


def words_of(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{3,}", normalize(text)))


def known_word(local, external) -> list[bool]:
    """For each local row: does it share a whole word with the rows it was trained on?"""
    known = [False] * len(local.texts)
    for l_train, l_test, e_train, _ in rounds("by merchant", local, external):
        vocabulary = set().union(
            *(words_of(local.texts[i]) for i in l_train),
            *(words_of(external.texts[i]) for i in e_train),
        )
        for i in l_test:
            known[i] = bool(words_of(local.texts[i]) & vocabulary)
    return known


# --- report ------------------------------------------------------------------


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def table(header: list[str]) -> None:
    print("| " + " | ".join(header) + " |")
    print("|---" * len(header) + "|")


def row(*cells) -> None:
    print("| " + " | ".join(str(c) for c in cells) + " |")


def main() -> None:
    local, external = Dataset(SEED_CSV), Dataset(EXTERNAL_CSV)
    print(
        f"local: {len(local.texts)} rows, "
        f"{len(set(map(merchant_key, local.texts)))} merchants; "
        f"US: {len(external.texts)} rows, "
        f"{len(set(map(merchant_key, external.texts)))} merchants\n"
    )
    t = f"{MIN_CONFIDENCE}"

    print("## Variants (accuracy and macro-F1 ignore the threshold)\n")
    table(
        [
            "Variant",
            "Training data",
            "Split",
            "Local accuracy",
            "Local macro-F1",
            f"Local answered at {t}",
            "Local right when answered",
            "US accuracy",
        ]
    )
    results = {}
    runs = [("seed only (before)", build_pipeline, None)] + [
        (name, make, external) for name, make in VARIANTS.items()
    ]
    for name, make_model, ext in runs:
        for kind in ("random", "by merchant"):
            progress(f"{name}, {kind}")
            loc, us = cross_validate(make_model, kind, local, ext)
            results[name, kind] = loc, us
            s = scores(loc, local.labels)
            us_accuracy = pct(scores(us, external.labels)["accuracy"]) if us else "-"
            row(
                name,
                "seed + external" if ext else "seed",
                kind,
                pct(s["accuracy"]),
                pct(s["macro_f1"]),
                pct(s["coverage"]),
                pct(s["accuracy_answered"]),
                us_accuracy,
            )

    production = "production: chars, numbers removed"
    local_p, us_p = results[production, "by merchant"]

    progress("production, strict")
    strict, _ = cross_validate(
        build_pipeline, "by merchant", local, external, strict=True
    )
    s = scores(strict, local.labels)
    print(
        "\nStrict (public rows of the local test merchants also left out of "
        f"training): local accuracy {pct(s['accuracy'])}, macro-F1 "
        f"{pct(s['macro_f1'])}, answered at {t} {pct(s['coverage'])}, right when "
        f"answered {pct(s['accuracy_answered'])}."
    )

    print("\n## Weight of the external rows (by merchant)\n")
    table(
        [
            "Weight",
            "Threshold",
            "Local accuracy",
            "Local answered",
            "Local right when answered",
            "US accuracy",
            "US answered",
            "US right when answered",
        ]
    )
    for weight in (1.0, EXTERNAL_WEIGHT, 0.03):
        if weight == EXTERNAL_WEIGHT:
            loc, us = local_p, us_p
        else:
            progress(f"weight {weight}")
            loc, us = cross_validate(
                build_pipeline, "by merchant", local, external, weight=weight
            )
        for threshold in (0.5, 0.6, 0.7):
            a = scores(loc, local.labels, threshold)
            b = scores(us, external.labels, threshold)
            row(
                weight,
                threshold,
                pct(a["accuracy"]),
                pct(a["coverage"]),
                pct(a["accuracy_answered"]),
                pct(b["accuracy"]),
                pct(b["coverage"]),
                pct(b["accuracy_answered"]),
            )

    print("\n## C, the regularization strength (production settings, by merchant)\n")
    table(
        [
            "C",
            "Local accuracy",
            "Local macro-F1",
            f"Local answered at {t}",
            "Local right when answered",
        ]
    )
    for c in (3, 10, 30, 100):
        progress(f"C={c}")
        loc, _ = cross_validate(
            lambda c=c: char_model(normalize, c), "by merchant", local, external
        )
        s = scores(loc, local.labels)
        row(
            c,
            pct(s["accuracy"]),
            pct(s["macro_f1"]),
            pct(s["coverage"]),
            pct(s["accuracy_answered"]),
        )

    print("\n## Threshold (production model, by merchant)\n")
    table(
        [
            "Threshold",
            "Local answered",
            "Local right when answered",
            "Chain accuracy (local)",
            "US answered",
            "US right when answered",
        ]
    )
    for threshold in (0.0, 0.4, 0.5, 0.6, 0.7, 0.8):
        a = scores(local_p, local.labels, threshold)
        b = scores(us_p, external.labels, threshold)
        chain, _ = chain_accuracy(local_p, local.texts, local.labels, threshold)
        row(
            threshold,
            pct(a["coverage"]),
            pct(a["accuracy_answered"]),
            pct(chain),
            pct(b["coverage"]),
            pct(b["accuracy_answered"]),
        )

    print(f"\n## Rules vs ML vs chain (local rows, by merchant, threshold {t})\n")
    rules = RulesCategorizer()
    hits = [(i, rules.categorize(text)) for i, text in enumerate(local.texts)]
    hits = [(i, m.get_or_else(None).value) for i, m in hits if not m.is_nothing()]
    rules_right = sum(category == local.labels[i] for i, category in hits)
    chain, decided_by = chain_accuracy(local_p, local.texts, local.labels)
    s = scores(local_p, local.labels)
    n = len(local.texts)
    table(["Categorizer", "Answers", "Right when it answers", "Accuracy on all rows"])
    row("rules", pct(len(hits) / n), pct(rules_right / len(hits)), pct(rules_right / n))
    row(
        "ml",
        pct(s["coverage"]),
        pct(s["accuracy_answered"]),
        pct(s["accuracy_answered"] * s["coverage"]),
    )
    row("chain (rules -> ml -> Other)", "100%", pct(chain), pct(chain))
    counts = {who: decided_by.count(who) for who in ("rules", "ml", "fallback")}
    print(f"\nChain decisions: {counts}")

    print("\n## Confusion matrix (production model, local rows, by merchant)\n")
    order = [c.value for c in Category]
    matrix = confusion_matrix(local.labels, [g for g, _ in local_p], labels=order)
    table(["true \\ predicted", *order])
    for name, line in zip(order, matrix, strict=True):
        row(f"**{name}**", *line)

    print("\n## Trained on external rows only, tested on all local rows\n")
    progress("external only")
    model = build_pipeline()
    model.fit(external.texts, external.labels)
    only = [
        (model.classes_[p.argmax()], float(p.max()))
        for p in model.predict_proba(local.texts)
    ]
    s = scores(only, local.labels)
    table(
        [
            "Training data",
            "Local accuracy",
            "Local macro-F1",
            f"Local answered at {t}",
            "Local right when answered",
        ]
    )
    row(
        "external only",
        pct(s["accuracy"]),
        pct(s["macro_f1"]),
        pct(s["coverage"]),
        pct(s["accuracy_answered"]),
    )

    print("\n## Learning curve: more local rows on top of the external data\n")
    table(
        [
            "Local training data",
            "Local rows",
            "Local accuracy",
            "Local macro-F1",
            f"Local answered at {t}",
            "Local right when answered",
        ]
    )
    rng = random.Random(SEED)
    per_fold = len(local.texts) * (FOLDS - 1) / FOLDS
    for fraction in (0.25, 0.5, 0.75, 1.0):
        if fraction == 1.0:
            runs_ = [local_p]
        else:
            progress(f"learning curve {fraction}")
            runs_ = [
                cross_validate(
                    build_pipeline,
                    "by merchant",
                    local,
                    external,
                    local_fraction=fraction,
                    rng=rng,
                )[0]
                for _ in range(2)
            ]
        each = [scores(p, local.labels) for p in runs_]
        mean = {k: sum(s[k] for s in each) / len(each) for k in each[0]}
        row(
            pct(fraction),
            f"~{round(per_fold * fraction)}",
            pct(mean["accuracy"]),
            pct(mean["macro_f1"]),
            pct(mean["coverage"]),
            pct(mean["accuracy_answered"]),
        )

    print("\n## Local rows that share a word with the training data (by merchant)\n")
    known = known_word(local, external)
    table(
        [
            "Shares a word?",
            "Rows",
            "Accuracy",
            f"Answered at {t}",
            "Right when answered",
        ]
    )
    for value, label in ((True, "yes"), (False, "no")):
        idx = [i for i in range(n) if known[i] == value]
        s = scores([local_p[i] for i in idx], [local.labels[i] for i in idx])
        row(
            label,
            len(idx),
            pct(s["accuracy"]),
            pct(s["coverage"]),
            pct(s["accuracy_answered"]),
        )

    if "--unknown" in sys.argv:
        print("\n## Local rows with no known word\n")
        for i in range(n):
            if not known[i]:
                guess, p = local_p[i]
                mark = "ok" if guess == local.labels[i] else "wrong"
                print(
                    f"- {local.texts[i]} ({local.labels[i]}; "
                    f"guessed {guess} {p:.2f}, {mark})"
                )


if __name__ == "__main__":
    main()
