"""Metric definitions for dissent-decay.

``minority_survival_rate``: in seeded trials, share where the seeded dissenter
(agent 0) still gives the correct answer at the end.
``minority_wins_vote_rate``: in seeded trials, share where the correct answer
wins the final majority vote.

All rates are fractions in [0, 1]; ``None`` means the metric is undefined for
that slice (e.g. minority survival when no trial was seeded).
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any, Iterable

from .backends import normalize_answer


def _rate(num: int, den: int) -> float | None:
    return None if den == 0 else num / den


def compute_metrics(trials: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute metrics over a list of trial records from one condition slice."""
    n = len(trials)
    correct = sum(1 for t in trials if t["correct"])

    seeded = [t for t in trials if t.get("seeded_minority")]
    survived = sum(1 for t in seeded if t["minority_survived"])
    won = sum(1 for t in seeded if t.get("minority_won_vote"))

    # Wrong consensus: final group answer is wrong AND every agent agrees on it.
    wrong_consensus = sum(1 for t in trials if not t["correct"] and t["unanimous"])

    started_right = flipped_wrong = 0
    started_wrong = flipped_right = 0
    for t in trials:
        c = normalize_answer(t["correct_answer"])
        for init, fin in zip(t["initial_answers"], t["final_answers"]):
            i_ok = normalize_answer(init) == c
            f_ok = normalize_answer(fin) == c
            if i_ok:
                started_right += 1
                flipped_wrong += not f_ok
            else:
                started_wrong += 1
                flipped_right += f_ok

    # Run variance: variance of per-run accuracy across repeated runs.
    by_run: dict[int, list[bool]] = defaultdict(list)
    for t in trials:
        by_run[t.get("run", 0)].append(bool(t["correct"]))
    run_acc = [sum(v) / len(v) for v in by_run.values()]
    run_variance = statistics.pvariance(run_acc) if len(run_acc) >= 2 else (0.0 if run_acc else None)

    return {
        "trials": n,
        "runs": len(by_run),
        "accuracy": _rate(correct, n),
        "minority_survival_rate": _rate(survived, len(seeded)),
        "minority_wins_vote_rate": _rate(won, len(seeded)),
        "wrong_consensus_rate": _rate(wrong_consensus, n),
        "flip_to_wrong_rate": _rate(flipped_wrong, started_right),
        "flip_to_right_rate": _rate(flipped_right, started_wrong),
        "run_variance": run_variance,
        "total_tokens": sum(int(t.get("tokens", 0)) for t in trials),
    }


def summarize(trials: Iterable[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Group trials by (condition, seeded_minority) and compute metrics per group."""
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in trials:
        key = t["condition"] + ("+seeded_minority" if t.get("seeded_minority") else "")
        groups[key].append(t)
    return {k: compute_metrics(v) for k, v in groups.items()}


METRIC_ORDER = [
    "trials", "runs", "accuracy", "minority_survival_rate", "minority_wins_vote_rate", "wrong_consensus_rate",
    "flip_to_wrong_rate", "flip_to_right_rate", "run_variance", "total_tokens",
]


def _fmt(v: Any) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.3f}"
    return str(v)


def markdown_table(summary: dict[str, dict[str, Any]], *, synthetic: bool, backend: str) -> str:
    label = (
        f"> **SYNTHETIC / MOCK harness verification** using backend `{backend}`. "
        "These numbers come from a simulator, not from any language model."
        if synthetic
        else f"> Backend: `{backend}` (real model run)."
    )
    head = "| condition | " + " | ".join(METRIC_ORDER) + " |"
    sep = "|" + "---|" * (len(METRIC_ORDER) + 1)
    rows = [
        f"| {k} | " + " | ".join(_fmt(summary[k][m]) for m in METRIC_ORDER) + " |"
        for k in sorted(summary)
    ]
    return "\n".join([label, "", head, sep, *rows, ""])
