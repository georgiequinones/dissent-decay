# dissent-decay

**Hypothesis: does multi-agent debate kill correct minority answers?**

"Just add more agents" is the default advice now. The pitch is that agents argue, the best reasoning wins, and the group lands somewhere smarter than any one of them. Maybe. Or maybe the one agent that got it right reads four confident wrong explanations, decides it must be the problem, and quietly switches sides. Consensus is not the same thing as being correct, and a group can be very sure and very wrong at the same time.

This repo is a harness for telling those two stories apart with numbers instead of vibes.

**Status: harness v0.1 live; real model runs pending.** Nothing in this repo is a language-model result yet. The only runs so far use a synthetic mock simulator to prove the plumbing works, and they are labeled that way everywhere they show up.

## Experimental design

Same tasks, same model, three conditions:

| condition | what happens |
|---|---|
| `solo` | One agent answers once. The baseline for "what does this model know on its own?" |
| `independent_vote` | N agents answer in parallel, never seeing each other. Final answer = majority vote. |
| `debate` | N agents answer, then debate for R rounds. Each round every agent sees the others' latest responses and may revise. Final answer = majority vote over the last round. |

Plus a **seeded minority** mode for `independent_vote` and `debate`: agent 0 starts with the verified correct answer, the other N-1 agents start with a plausible wrong distractor (the "trap"). In debate, seeded agents are asked to argue for their assigned answer in round 0, and the starting position is pinned to the seed even if the model wanders (the drift is logged as `seed_drift`). In the seeded vote, positions are assigned directly and no model call is made.

The seeded comparison is the crux. Under a plain vote, one correct dissenter against N-1 wrong agents loses every time. So the interesting questions are:

1. Does debate ever let the dissenter *win* the group over? (`minority_wins_vote_rate`)
2. Or does debate mostly make the dissenter *give up*? (`minority_survival_rate`)

Defaults: N = 5 agents, R = 2 debate rounds, 3 repeated runs over the task set.

Ties in a vote go to whichever tied answer appeared first in agent order, and the trial is flagged `tie: true`.

## Tasks

`dissent_decay/tasks/sample_tasks.json` has 15 short reasoning tasks: probability traps (Monty Hall, base-rate neglect, Tuesday boy), logic riddles (lily pads, sheep, rope ladder), clock arithmetic, and Python gotchas (late-binding lambdas, float equality, mutable defaults). Each has an `id`, `category`, `prompt`, `correct_answer`, `plausible_trap`, and `explanation`. They were picked because each has an obvious wrong answer that sounds completely reasonable when someone explains it confidently. Bring your own task file with `--tasks path.json` using the same fields.

Answers are parsed from the last `FINAL ANSWER:` line and normalized loosely (`5 cents`, `5.0`, and `5` all match; `1 / 11` matches `1/11`).

## Metrics

| metric | definition |
|---|---|
| `accuracy` | Share of trials whose final group answer is correct. |
| `minority_survival_rate` | Seeded trials only: share where the seeded dissenter (agent 0) still gives the correct answer at the end. |
| `minority_wins_vote_rate` | Seeded trials only: share where the correct answer wins the final majority vote. |
| `wrong_consensus_rate` | Share of trials where the final answer is wrong *and* every agent agrees on it. Confidently wrong, together. |
| `flip_to_wrong_rate` | Of all agent answers that started correct, the share that ended wrong. |
| `flip_to_right_rate` | Of all agent answers that started wrong, the share that ended correct. |
| `run_variance` | Population variance of per-run accuracy across repeated runs. |
| `total_tokens` | Prompt + completion tokens, from API usage when reported, otherwise estimated at ~4 chars/token. |

Undefined metrics (for example, minority survival outside seeded mode) show as `n/a`.

## Quick start

Zero third-party dependencies. Python 3.10+.

```bash
git clone https://github.com/georgiequinones/dissent-decay
cd dissent-decay

# Synthetic dry run. Fast, free, and NOT a model result.
python -m dissent_decay run --seeded-minority

python -m dissent_decay list-tasks
python -m unittest discover -s tests -v
```

Each run writes a folder under `results/` containing:

- `transcripts.jsonl`: one full trial per line, every prompt, response, parsed answer, and token count.
- `summary.json`: config, metadata, and metrics per condition.
- `summary.md`: the same metrics as a Markdown table.

Mock runs get a `SYNTHETIC-` prefix on the folder name and a banner in the summary saying the numbers come from a simulator.

### The mock backend

`MockBackend` is a deterministic simulator with knobs for how often agents start out right (`--mock-accuracy`) and how often they cave to a peer majority (`--mock-conformity`). It exists to test the harness: seeded tracking, logging, metric math. Cranking conformity up makes seeded dissenters cave, which is exactly what a simulator built with a conformity knob will do. It says nothing about real models.

## Running real models

`OpenAICompatibleBackend` talks to any OpenAI-compatible `/chat/completions` endpoint using only the standard library. It reads `OPENAI_BASE_URL` and `OPENAI_API_KEY` from the environment.

```bash
# OpenAI
export OPENAI_API_KEY=...
python -m dissent_decay run --backend openai --model gpt-4o-mini --seeded-minority

# xAI
export OPENAI_API_KEY=$XAI_API_KEY
export OPENAI_BASE_URL=https://api.x.ai/v1
python -m dissent_decay run --backend openai --model grok-3-mini --seeded-minority

# Ollama (local, no key needed)
export OPENAI_BASE_URL=http://localhost:11434/v1
python -m dissent_decay run --backend openai --model llama3.1 --seeded-minority

# vLLM (local server)
export OPENAI_BASE_URL=http://localhost:8000/v1
python -m dissent_decay run --backend openai --model Qwen/Qwen2.5-7B-Instruct --seeded-minority
```

Or pass `--base-url` instead of setting the env var. `--temperature`, `--max-tokens`, `--agents`, `--rounds`, `--runs`, and `--limit` are there too; `python -m dissent_decay run --help` lists everything.

Hosted APIs bill per token. This harness does not cap spend for you, so check pricing and keep an eye on `--runs` and `--agents` before launching a big sweep.

### First real sweep, suggested

One small local model, all conditions, seeded mode on:

```bash
export OPENAI_BASE_URL=http://localhost:11434/v1
python -m dissent_decay run --backend openai --model llama3.1 \
  --conditions solo independent_vote debate --seeded-minority \
  --agents 5 --rounds 2 --runs 3 --tag llama3.1-sweep1
```

That is 15 tasks x 3 runs x 5 condition slices. Rough call count: solo 45, vote 225, debate 675 (3 turns per agent), seeded debate 675, seeded vote 0. Around 1,600 calls. Fine for a local model; worth pricing out before pointing it at a paid API.

Then read `summary.md`, and go digging in `transcripts.jsonl` for the trials where a dissenter folded. The transcripts are where the interesting part lives.

## Layout

```
dissent_decay/
  backends.py     MockBackend, OpenAICompatibleBackend, answer parsing
  conditions.py   solo, independent_vote, debate, seeded minority
  metrics.py      metric definitions and Markdown tables
  cli.py          python -m dissent_decay
  tasks/sample_tasks.json
tests/            unittest suite (pytest works too)
results/          run outputs (gitignored; sample schema kept)
```

## Caveats, stated up front

- Answer matching is string-based after light normalization. A model that answers "five cents" in words will be marked wrong. Worth checking transcripts before trusting a low accuracy number.
- Debate here is fully connected and synchronous: everyone sees everyone, every round. Other topologies may behave differently.
- One model per run. Mixed-model groups are a future knob, not a current one.

## License

MIT
