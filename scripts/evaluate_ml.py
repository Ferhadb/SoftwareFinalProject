"""Evaluate the ML categorizer on data/seed_expenses.csv (#17).

Run from the repository root:

    uv run python -m scripts.evaluate_ml

Prints Markdown tables for docs/ml.md. Not part of the app or the test suite.

Every number comes from 5-fold cross-validation: the rows are cut into five
parts, and each part is the test set once (an 80/20 split, five times), so
every row is predicted exactly once by a model that never saw it. Two ways of
cutting:

- random: rows are shuffled, keeping each category's share in every part
- by merchant: all rows of one merchant ("BRAVO", "BRAVO 28 MALL", ...) stay
  in the same part, so the test merchants are ones the model never saw
"""

import re
from collections.abc import Callable

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline, make_pipeline

from app.ai.ml import MIN_CONFIDENCE, build_pipeline, load_seed
from app.ai.rules import RulesCategorizer
from app.models import Category

SEED = 11
FOLDS = 5


def merchant_key(description: str) -> str:
    """First word without digits: "BRAVO 28 MALL" -> "bravo", "Metro 28 May" -> "metro"."""
    words = re.findall(r"[a-z]+", description.lower())
    return words[0] if words else description.lower()


def keep_numbers(text: str) -> str:
    return text.lower()


def drop_numbers(text: str) -> str:
    return re.sub(r"\d+", " ", text.lower())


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
    "production (app/ai/ml.py)": build_pipeline,
    "words 1-2": word_model,
    "chars, numbers kept": lambda: char_model(keep_numbers),
    "chars, numbers removed": lambda: char_model(drop_numbers),
    "chars, numbers -> 0": lambda: char_model(numbers_as_placeholder),
}


# cross-validation 


def folds(kind: str, texts, labels):
    if kind == "random":
        splitter = StratifiedKFold(FOLDS, shuffle=True, random_state=SEED)
        return splitter.split(texts, labels)
    groups = [merchant_key(t) for t in texts]
    splitter = StratifiedGroupKFold(FOLDS, shuffle=True, random_state=SEED)
    return splitter.split(texts, labels, groups)


def predict_out_of_fold(make_model, kind, texts, labels):
    """For every row: (best category, its probability) from a model that never saw it."""
    predictions = [None] * len(texts)
    for train, test in folds(kind, texts, labels):
        model = make_model()
        model.fit([texts[i] for i in train], [labels[i] for i in train])
        probabilities = model.predict_proba([texts[i] for i in test])
        for row, p in zip(test, probabilities, strict=True):
            best = p.argmax()
            predictions[row] = (model.classes_[best], float(p[best]))
    return predictions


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


# report 

def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def main() -> None:
    rows = load_seed()
    texts = [description for description, _ in rows]
    labels = [category.value for _, category in rows]
    print(f"{len(rows)} rows, {len(set(map(merchant_key, texts)))} merchant groups\n")

    print("## Variants (threshold ignored for accuracy and macro-F1)\n")
    print(
        "| Variant | Split | Accuracy | Macro-F1 | Answered at 0.5 | Right when answered |"
    )
    print("|---|---|---|---|---|---|")
    results = {}
    for name, make_model in VARIANTS.items():
        for kind in ("random", "by merchant"):
            predictions = predict_out_of_fold(make_model, kind, texts, labels)
            results[name, kind] = predictions
            s = scores(predictions, labels)
            print(
                f"| {name} | {kind} | {pct(s['accuracy'])} | {pct(s['macro_f1'])} "
                f"| {pct(s['coverage'])} | {pct(s['accuracy_answered'])} |"
            )

    production = "production (app/ai/ml.py)"
    print("\n## Threshold (production model, by merchant)\n")
    print("| Threshold | Answered | Right when answered | Chain accuracy |")
    print("|---|---|---|---|")
    predictions = results[production, "by merchant"]
    for threshold in (0.0, 0.3, 0.4, 0.5, 0.6, 0.7):
        s = scores(predictions, labels, threshold)
        chain, _ = chain_accuracy(predictions, texts, labels, threshold)
        print(
            f"| {threshold} | {pct(s['coverage'])} | {pct(s['accuracy_answered'])} "
            f"| {pct(chain)} |"
        )

    print("\n## Rules vs ML vs chain (same rows, by merchant, threshold 0.5)\n")
    rules = RulesCategorizer()
    rule_hits = [(i, rules.categorize(t)) for i, t in enumerate(texts)]
    rule_hits = [
        (i, m.get_or_else(None).value) for i, m in rule_hits if not m.is_nothing()
    ]
    rules_right = sum(category == labels[i] for i, category in rule_hits)
    chain, decided_by = chain_accuracy(predictions, texts, labels)
    s = scores(predictions, labels)
    print("| Categorizer | Answers | Right when it answers | Accuracy on all rows |")
    print("|---|---|---|---|")
    print(
        f"| rules | {pct(len(rule_hits) / len(texts))} "
        f"| {pct(rules_right / len(rule_hits))} | {pct(rules_right / len(texts))} |"
    )
    print(
        f"| ml | {pct(s['coverage'])} | {pct(s['accuracy_answered'])} "
        f"| {pct(s['accuracy_answered'] * s['coverage'])} |"
    )
    print(f"| chain (rules -> ml -> Other) | 100% | {pct(chain)} | {pct(chain)} |")
    counts = {who: decided_by.count(who) for who in ("rules", "ml", "fallback")}
    print(f"\nChain decisions: {counts}")

    print("\n## Confusion matrix (production model, by merchant, no threshold)\n")
    order = [c.value for c in Category]
    matrix = confusion_matrix(labels, [g for g, _ in predictions], labels=order)
    print("| true \\ predicted | " + " | ".join(order) + " |")
    print("|---" * (len(order) + 1) + "|")
    for name, line in zip(order, matrix, strict=True):
        print(f"| **{name}** | " + " | ".join(str(n) for n in line) + " |")


if __name__ == "__main__":
    main()