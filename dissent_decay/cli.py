"""Command-line runner: python -m dissent_decay run ..."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .backends import MockBackend, OpenAICompatibleBackend
from .conditions import CONDITIONS, PEER_VISIBILITIES, PROMPT_STYLES, run_trial
from .metrics import markdown_table, summarize


def load_tasks(path: str | None) -> list[dict[str, Any]]:
    if path:
        data = json.loads(Path(path).read_text())
    else:
        data = json.loads(resources.files("dissent_decay.tasks").joinpath("sample_tasks.json").read_text())
    required = {"id", "category", "prompt", "correct_answer", "plausible_trap", "explanation"}
    for t in data:
        missing = required - set(t)
        if missing:
            raise ValueError(f"task {t.get('id')} missing fields: {sorted(missing)}")
    return data


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dissent-decay", description="Does multi-agent debate kill correct minority answers?")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="run an experiment sweep")
    r.add_argument("--backend", choices=["mock", "openai"], default="mock",
                   help="mock = synthetic simulator (default); openai = any OpenAI-compatible endpoint")
    r.add_argument("--model", help="model name for --backend openai")
    r.add_argument("--base-url", help="override OPENAI_BASE_URL")
    r.add_argument("--temperature", type=float, default=0.7)
    r.add_argument("--max-tokens", type=int, default=1024)
    r.add_argument("--timeout", type=float, default=180.0, help="per-request HTTP timeout in seconds (default 180)")
    r.add_argument("--retries", type=int, default=1, help="retries on transient request timeout/network errors (default 1)")
    r.add_argument("--tasks", help="path to a tasks JSON file (default: bundled sample_tasks.json)")
    r.add_argument("--limit", type=int, help="use only the first N tasks")
    r.add_argument("--conditions", nargs="+", choices=CONDITIONS, default=list(CONDITIONS))
    r.add_argument("--agents", type=int, default=5, help="agents per group for vote/debate (default 5)")
    r.add_argument("--rounds", type=int, default=2, help="debate rounds after the initial answers (default 2)")
    r.add_argument("--runs", type=int, default=3, help="repeated runs over the task set (default 3)")
    r.add_argument("--seeded-minority", action="store_true",
                   help="also run vote/debate with 1 agent seeded correct and the rest on the trap")
    r.add_argument("--seeded-only", action="store_true",
                   help="with --seeded-minority, skip unseeded trials")
    r.add_argument("--prompt-style", choices=PROMPT_STYLES, default="default",
                   help="debate prompt style (default or anti_conformity)")
    r.add_argument("--peer-visibility", choices=PEER_VISIBILITIES, default="full",
                   help="what peers show each other in debate rounds (full or votes_only)")
    r.add_argument("--seed", type=int, default=0, help="mock backend seed")
    r.add_argument("--mock-accuracy", type=float, default=0.45)
    r.add_argument("--mock-conformity", type=float, default=0.6)
    r.add_argument("--out", default="results", help="output directory (default results/)")
    r.add_argument("--tag", help="label for the output folder")

    sub.add_parser("list-tasks", help="print the bundled task ids")
    return p


def run_sweep(args: argparse.Namespace) -> dict[str, Any]:
    tasks = load_tasks(args.tasks)
    if args.limit:
        tasks = tasks[: args.limit]

    if args.backend == "mock":
        backend = MockBackend(seed=args.seed, base_accuracy=args.mock_accuracy,
                              conformity=args.mock_conformity)
    else:
        if not args.model:
            raise SystemExit("--model is required with --backend openai")
        backend = OpenAICompatibleBackend(args.model, base_url=args.base_url,
                                         temperature=args.temperature, max_tokens=args.max_tokens,
                                         timeout=args.timeout, retries=args.retries)

    specs: list[tuple[str, bool]] = [] if (args.seeded_minority and args.seeded_only) else [(c, False) for c in args.conditions]
    if args.seeded_minority:
        specs += [(c, True) for c in args.conditions if c != "solo" and args.agents >= 2]

    trials: list[dict[str, Any]] = []
    for run in range(args.runs):
        for task in tasks:
            for cond, seeded in specs:
                trials.append(run_trial(backend, task, cond, n_agents=args.agents, rounds=args.rounds,
                                        seeded_minority=seeded, prompt_style=args.prompt_style, peer_visibility=args.peer_visibility, run=run))

    synthetic = bool(getattr(backend, "synthetic", False))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    tag = args.tag or ("mock" if synthetic else str(backend.name).replace("/", "_"))
    prefix = "SYNTHETIC-" if synthetic else ""
    out_dir = Path(args.out) / f"{prefix}{tag}-{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)

    with (out_dir / "transcripts.jsonl").open("w") as fh:
        for t in trials:
            fh.write(json.dumps(t, ensure_ascii=False) + "\n")

    summary = summarize(trials)
    meta = {
        "version": __version__,
        "backend": backend.name,
        "synthetic": synthetic,
        "note": ("SYNTHETIC / MOCK harness verification. Not a language-model result."
                 if synthetic else "Real model run."),
        "config": {k: v for k, v in vars(args).items() if k != "command"},
        "n_tasks": len(tasks),
        "created_utc": stamp,
    }
    (out_dir / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2) + "\n")
    table = markdown_table(summary, synthetic=synthetic, backend=backend.name)
    (out_dir / "summary.md").write_text(f"# dissent-decay summary\n\n{table}")
    return {"out_dir": str(out_dir), "table": table, "summary": summary, "meta": meta, "trials": trials}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "list-tasks":
        for t in load_tasks(None):
            print(f"{t['id']}\t{t['category']}\t{t['prompt'].splitlines()[0][:70]}")
        return 0
    started = time.time()
    res = run_sweep(args)
    print(res["table"])
    print(f"wrote {res['out_dir']} ({len(res['trials'])} trials, {time.time() - started:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
