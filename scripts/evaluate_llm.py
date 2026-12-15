"""Measure the LLM step (#18) on the local seed rows with the real API.

Needs LLM_API_KEY in .env. Run from the repository root:

    uv run python -m scripts.evaluate_llm              # 417 calls the first time
    uv run python -m scripts.evaluate_llm --rpm 10     # slower, for strict free-tier limits

Every answer is saved in a cache file in the system temp folder, so a second
run makes no new calls. Delete the file (path printed at the end) to ask again.

The LLM never saw this data, so all 417 rows are a fair test. ML predictions
come from the same by-merchant cross-validation as scripts/evaluate_ml.py, so
the chain numbers here can be compared with docs/ml.md.
"""

import argparse
import json
import statistics
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from sklearn.metrics import confusion_matrix

from app.ai.llm import HttpLLMAdapter, LLMUnavailable, build_prompt, parse_category
from app.ai.ml import EXTERNAL_CSV, MIN_CONFIDENCE, SEED_CSV, build_pipeline
from app.ai.rules import RulesCategorizer
from app.core.config import get_settings
from app.models import Category
from scripts.evaluate_ml import Dataset, cross_validate, pct, row, table

CACHE = Path(tempfile.gettempdir()) / "spendsmart_llm_answers.json"


def ask_all(texts, adapter, model, rpm):
    """Raw reply and latency for every text that got an answer, plus the errors.

    Only answers are cached: a text that failed (e.g. the daily limit was hit)
    is asked again on the next run.
    """
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    answers = cache.setdefault(model, {})
    pause = 60 / rpm
    new_calls = 0
    errors: dict[str, str] = {}
    for n, text in enumerate(texts, 1):
        if text in answers:
            continue
        for attempt in range(4):
            started = time.perf_counter()
            try:
                reply = adapter.complete(build_prompt(text))
                answers[text] = {
                    "reply": reply,
                    "seconds": time.perf_counter() - started,
                }
                break
            except LLMUnavailable as exc:
                if str(exc) == "HTTP 429" and attempt < 3:  # rate limit: wait, retry
                    print(
                        f"... rate limited, waiting 30 s ({n}/{len(texts)})",
                        file=sys.stderr,
                        flush=True,
                    )
                    time.sleep(30)
                    continue
                errors[text] = str(exc)
                break
        new_calls += 1
        CACHE.write_text(json.dumps(cache, indent=1))  # progress survives Ctrl+C
        print(f"... {n}/{len(texts)}", file=sys.stderr, flush=True)
        time.sleep(pause)
    return answers, errors, new_calls


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rpm", type=float, default=15, help="max requests per minute")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.llm_api_key:
        sys.exit("LLM_API_KEY is not set (put it in .env)")
    adapter = HttpLLMAdapter.from_settings(settings)

    local, external = Dataset(SEED_CSV), Dataset(EXTERNAL_CSV)
    answers, failed, new_calls = ask_all(
        local.texts, adapter, settings.llm_model, args.rpm
    )
    replies = [answers[t]["reply"] if t in answers else None for t in local.texts]
    errors = Counter(failed.values())
    llm = [
        parse_category(r).map(lambda c: c.value).get_or_else(None) if r else None
        for r in replies
    ]

    print(
        f"\nModel: {settings.llm_model}. {len(local.texts)} local rows, "
        f"{new_calls} new calls this run.\n"
    )

    print("## The LLM alone (all local rows)\n")
    answered = [i for i, c in enumerate(llm) if c is not None]
    right = sum(llm[i] == local.labels[i] for i in answered)
    seconds = [answers[t]["seconds"] for t in local.texts if t in answers]
    table(
        [
            "Answers",
            "Right when it answers",
            "Accuracy on all rows",
            "Median latency",
            "90th percentile latency",
            "Errors",
        ]
    )
    row(
        pct(len(answered) / len(llm)),
        pct(right / len(answered)) if answered else "-",
        pct(right / len(llm)),
        f"{statistics.median(seconds):.2f} s" if seconds else "-",
        f"{statistics.quantiles(seconds, n=10)[-1]:.2f} s" if len(seconds) > 1 else "-",
        dict(errors) or "none",
    )
    unparsed = Counter(
        r.strip()[:30]
        for r, c in zip(replies, llm, strict=True)
        if r is not None and c is None
    )
    print(
        f"\nReplies that were not a category: {dict(unparsed.most_common(8)) or 'none'}"
    )

    print("\n## The chain (local rows; ML by merchant, as in docs/ml.md)\n")
    print("... ML cross-validation", file=sys.stderr, flush=True)
    ml, _ = cross_validate(build_pipeline, "by merchant", local, external)
    rules = RulesCategorizer()
    results = {}
    for with_llm in (False, True):
        final, who = [], []
        for i, text in enumerate(local.texts):
            rule = rules.categorize(text)
            guess, p = ml[i]
            if not rule.is_nothing():
                final.append(rule.get_or_else(None).value)
                who.append("rules")
            elif p >= MIN_CONFIDENCE:
                final.append(guess)
                who.append("ml")
            elif with_llm and llm[i] is not None:
                final.append(llm[i])
                who.append("llm")
            else:
                final.append(Category.OTHER.value)
                who.append("fallback")
        results[with_llm] = final, who
    table(
        ["Chain", "Accuracy", "Decided by rules", "by ML", "by LLM", "Fallback (Other)"]
    )
    for with_llm, name in (
        (False, "rules -> ml -> Other"),
        (True, "rules -> ml -> llm -> Other"),
    ):
        final, who = results[with_llm]
        accuracy = sum(f == t for f, t in zip(final, local.labels, strict=True))
        row(
            name,
            pct(accuracy / len(final)),
            who.count("rules"),
            who.count("ml"),
            who.count("llm"),
            who.count("fallback"),
        )

    final, who = results[True]
    llm_rows = [i for i, w in enumerate(who) if w == "llm"]
    llm_right = sum(final[i] == local.labels[i] for i in llm_rows)
    print(
        f"\nRows the LLM decided in the chain: {len(llm_rows)}, "
        f"right: {pct(llm_right / len(llm_rows)) if llm_rows else '-'}"
    )

    print("\n## Confusion matrix (full chain)\n")
    order = [c.value for c in Category]
    matrix = confusion_matrix(local.labels, final, labels=order)
    table(["true \\ predicted", *order])
    for name, line in zip(order, matrix, strict=True):
        row(f"**{name}**", *line)

    print(f"\nAnswers are cached in {CACHE}")


if __name__ == "__main__":
    main()
