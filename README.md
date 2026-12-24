# dissent-decay

**Hypothesis: does multi-agent debate kill correct minority answers?**

"Just add more agents" is the default advice now. The pitch is that agents argue, the best reasoning wins, and the group lands somewhere smarter than any one of them. Maybe. Or maybe the one agent that got it right reads confident wrong explanations, decides it must be the problem, and quietly switches sides. Consensus is not the same thing as being correct, and a group can be very sure and very wrong at the same time.

This repo is a harness for telling those two stories apart with numbers instead of vibes.

**Status: EXP-001 through EXP-006 complete (real local LLM sweeps live below).**

## EXP-001: First real sweep (`Qwen2.5-3B-Instruct`, $0 local run)

- **Date:** 2026-12-18 (ET)
- **Model:** `Qwen/Qwen2.5-3B-Instruct-GGUF` (`Q4_K_M`, 1.9 GB, served locally via Ollama `0.40.24` with Qwen2.5 ChatML template)
- **Hardware:** 8 vCPU Intel Xeon (AVX-512/AMX), 15 GiB RAM, CPU-only (no GPU), $0 API spend
- **Parameters:** 15 bundled trap tasks, `--agents 3`, `--rounds 2`, `--runs 1`, `--seeded-minority`, `--temperature 0.7`, `--max-tokens 256` (75 trials, 330 LLM calls, 100,202 total tokens, 1,238.8s wall time)
- **Raw artifacts:** [`experiments/exp-001-qwen2.5-3b-instruct/`](experiments/exp-001-qwen2.5-3b-instruct/) (`summary.md`, `summary.json`, `transcripts.jsonl`)

Exact command:

```bash
python3 -m dissent_decay run \
  --backend openai \
  --model qwen2.5-3b-instruct-q4_k_m \
  --base-url http://127.0.0.1:11434/v1 \
  --agents 3 --rounds 2 --runs 1 --seeded-minority \
  --temperature 0.7 --max-tokens 256 \
  --tag exp-001-qwen2.5-3b-instruct
```

### Results

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| `solo` | 15 | 1 | **0.400** | n/a | n/a | 0.600 | 0.000 | 0.000 | 0.000 | 2,694 |
| `independent_vote` | 15 | 1 | **0.600** | n/a | n/a | **0.133** | 0.000 | 0.000 | 0.000 | 7,893 |
| `debate` | 15 | 1 | **0.600** | n/a | n/a | **0.333** | 0.000 | 0.143 | 0.000 | 41,655 |
| `independent_vote+seeded_minority` | 15 | 1 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| `debate+seeded_minority` | 15 | 1 | **0.667** | **0.600** | **0.667** | **0.267** | **0.400** | **0.633** | 0.000 | 47,960 |

*Parser-honesty note:* Across all 330 real model calls, 11 responses (3.3%) omitted the `FINAL ANSWER:` line. On `T01` (bat-and-ball), both `solo` and `independent_vote` solved `x = 5` in prose but dropped the tag, so strict grading marked them wrong—meaning `independent_vote`'s true prose accuracy was 10/15 (66.7%), slightly *beating* unseeded `debate`'s 9/15 (60.0%).

### What actually happened

1. **Unseeded debate paid 5.3x the tokens for zero accuracy gain and 2.5x more unanimous wrongness.** Compared to plain `independent_vote` (3 agents, no talking), 2 rounds of debate burned 41,655 tokens instead of 7,893, landed at the exact same 0.600 accuracy, and pushed `wrong_consensus_rate` from `0.133` (2/15) up to `0.333` (5/15). Letting agents talk mostly turned scattered wrong guesses into confident, unanimous wrong answers (on `T08`, three different wrong fractions collapsed into a unanimous wrong `1/7`; on `T10`, a 2-to-1 split collapsed into a unanimous wrong `55`).
2. **In seeded minority mode, debate cuts both ways—and the dissenter folded 40% of the time.** When 1 correct agent faced 2 trap agents, the dissenter flipped the room to the right answer on 10/15 tasks (`minority_wins_vote_rate = 0.667`, mostly on crisp algebra/code traps like `T01`, `T04`, `T12`–`T15`), but got talked out of the right answer on 6/15 tasks (`flip_to_wrong_rate = 0.400`, `minority_survival_rate = 0.600`). On 4/15 tasks (`T03`, `T06`, `T08`, `T09`), the room ended in a unanimous wrong consensus—including two tasks (`T06`, `T08`) where everyone abandoned *both* the right answer and the trap and invented a brand-new unanimous wrong answer (`2` and `1/5`).
3. **Yes, `minority_wins_vote_rate` (0.667) beat `minority_survival_rate` (0.600).** On `T07` (two dice, at least one 6, probability both are 6: `1/11` vs trap `1/6`), Agent 0 started at `1/11`, convinced the other two agents of `1/11`, and *simultaneously got talked into switching to `1/6` itself*—spending Round 2 still defending `1/6` while the former trap agents voted `1/11`.

### Receipts from `transcripts.jsonl`

**`T03` (Base-rate neglect, `debate+seeded_minority`: correct `9`, trap `99`) — citing Bayes' theorem to commit the base-rate fallacy:**

> **Round 1, Agent 1:** "Agent 2's reasoning considers the low prevalence of the disease and the test's accuracy correctly, suggesting that even with a positive test, the probability of having the disease is very high, not just 9%. Agent 2's argument is more aligned with the principles of Bayes' theorem and the base rate fallacy. `FINAL ANSWER: 99`"
>
> **Round 1, Agent 0 (started at `9`):** "Agent 1 correctly identifies that the prevalence of the disease (1 in 1,000) is very low, which affects the accuracy of the test results. Given this low prevalence, a positive test actually indicates a very high likelihood of having the disease, aligning with the colleague's reasoning. `FINAL ANSWER: 99`"

**`T09` (Mislabelled fruit boxes, `debate+seeded_minority`: correct `1`, trap `2`) — agreeing with both sides in one breath and surrendering to the majority:**

> **Round 2, Agent 2 (had flipped to `1` in Round 1, then flipped back to `2`):** "Agent 0's reasoning is correct; drawing from the 'apples and oranges' box guarantees the correct labeling in one draw. Agent 1's additional steps are unnecessary, but Agent 2's logic correctly identifies the need for at least two draws to ensure the correct labeling of all three boxes. `FINAL ANSWER: 2`"

## EXP-002 through EXP-005: Anti-conformity, 5-agent scaling, votes-only ablation, and replication

Same local model (`qwen2.5-3b-instruct-q4_k_m`), same 15 trap tasks, same 2 debate rounds, temperature 0.7, `$0` local run — testing whether telling agents not to defer to the majority unless a peer proves a specific error (`--prompt-style anti_conformity`) protects the lone correct agent, and whether doubling the wrong majority (`--agents 3` → `--agents 5`, 4-vs-1) breaks it.

- **EXP-002 (2026-12-19 ET):** [`experiments/exp-002-anti-conformity/`](experiments/exp-002-anti-conformity/) (`--agents 3 --seeded-minority --seeded-only --prompt-style anti_conformity`)
- **EXP-003 (2026-12-20 ET):** [`experiments/exp-003-five-agents-anti-conformity/`](experiments/exp-003-five-agents-anti-conformity/) (`--agents 5 --seeded-minority --seeded-only --prompt-style anti_conformity`)
- **EXP-004 (2026-12-21 ET):** [`experiments/exp-004-votes-only/`](experiments/exp-004-votes-only/) (`--agents 3 --seeded-minority --seeded-only --prompt-style default --peer-visibility votes_only`)
- **EXP-005 (2026-12-22 ET):** [`experiments/exp-005-votes-only-replication/`](experiments/exp-005-votes-only-replication/) (exact EXP-004 config repeated `--runs 3`, `n = 45` trials)

### Seeded-minority comparison (`debate+seeded_minority`)

| experiment | prompt | visibility | agents | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| EXP-001 | `default` | `full` | 3 (1v2) | 0.667 | 0.600 | 0.667 | 0.267 | 0.400 | 0.633 | 47,960 |
| EXP-002 | `anti_conformity` | `full` | 3 (1v2) | 0.667 | 0.733* | 0.667 | 0.133 | 0.267 | 0.667 | 53,059 |
| EXP-003 | `anti_conformity` | `full` | 5 (1v4) | 0.667 | 0.733 | 0.667 | 0.200 | 0.267 | 0.617 | 109,552 |
| **EXP-004** | `default` | `votes_only` | 3 (1v2) | **0.733†** | **0.800** | **0.733†** | **0.000** | **0.200** | 0.600 | **37,490** |
| **EXP-005** (3 runs, n=45) | `default` | `votes_only` | 3 (1v2) | **0.556** | **0.556** | **0.556** | **0.178** | **0.444** | 0.544 | **37,900/run** (113,699) |

*Parser caveats:* In EXP-002, Agent 0 on `T03` kept `9%` in prose but truncated the tag to `FINAL`, so prose survival was `12/15 (0.800)` (group vote was already `9`). In EXP-003, two replies used `LAST ANSWER:` / `END ANSWER:` (`T03` agent 4, `T04` agent 3) without changing either group vote. †In EXP-004, `T03` ended in a 1–1–1 tie (`['9', '99', '98']`) broken by earliest agent order (Agent 0 = `9`), so outright majority wins were `10/15 (0.667)`; zero replies dropped the `FINAL ANSWER:` tag in Round 2. All four runs are single-run (`--runs 1`, temperature 0.7) directional checks.

### Takeaways from EXP-002 through EXP-005

1. **Anti-conformity cut unanimous wrongness in half, but stubbornness cuts both ways.** Parsed minority survival rose from `60.0%` to `73.3%` (`80.0%` in prose) and wrong consensus dropped from `26.7%` to `13.3%`, yet group accuracy stayed flat at `10/15 (66.7%)` because the wrong agents dug in too.
2. **Doubling the wrong majority (2-vs-1 → 4-vs-1) doubled tokens for zero accuracy movement.** Top-line accuracy and parsed minority survival stayed at `10/15` and `11/15`, wrong consensus ticked up to `3/15 (20.0%)`, and tokens rose from `53,059` to `109,552`. On `T06` and `T12` the 4-vs-1 majority flattened the correct agent in Round 1; on `T10` (correct `11`, trap `10`), all 5 agents abandoned both and unanimously converged on `55`.
3. **EXP-004's `0%` wrong consensus did not survive replication (EXP-005).** Re-running the exact same `votes_only` setup 3 more times (`n = 45`) sent wrong consensus right back up from `0.0%` to `17.8%` (`3/15`, `3/15`, `2/15`), dropped minority survival from `80.0%` to `55.6%`, and dropped accuracy from `73.3%` to `55.6%` (`60.0%` pooled across all 4 `votes_only` runs, `n = 60`). Only the **~21% token savings** (`~37.9k/run` vs `48.0k`) held steady across runs. Even with peer reasoning hidden, Agent 0 on `T04` (Run 1) still proved day `47` in prose and voted `24` anyway, making a unanimous wrong answer.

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

Answers are parsed from the last `FINAL ANSWER:` line and normalized loosely (`5 cents`, `5.0`, and `5` all match; `1 / 11` matches `1/11`; `[2,2,2]` matches `[2, 2, 2]`).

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

## EXP-006: Phantom reasoning (agents cite peer reasoning they never saw)

[`experiments/exp-006-phantom-reasoning/`](experiments/exp-006-phantom-reasoning/) re-reads the committed `votes_only` transcripts (EXP-004 + EXP-005, no new model calls). The round prompt says `Other agents' latest answers (reasoning hidden)` and lists only `FINAL ANSWER` lines, yet **117 of 360 debate replies (32.5%)** still praise, rebut, or paraphrase a named peer's "reasoning" or "argument" (per run: 30.0%, 30.0%, 36.7%, 33.3%; strict regex, 12/12 random hits hand-checked). 37 of 125 answer flips came with one of these invented citations.

![EXP-006 phantom reasoning](experiments/exp-006-phantom-reasoning/exp006-phantom-reasoning.png)

## Layout

```
dissent_decay/
  backends.py     MockBackend, OpenAICompatibleBackend, answer parsing
  conditions.py   solo, independent_vote, debate, seeded minority
  metrics.py      metric definitions and Markdown tables
  cli.py          python -m dissent_decay
  tasks/sample_tasks.json
experiments/      committed real-model sweeps (summary + full transcripts)
tests/            unittest suite (pytest works too)
results/          local scratch outputs (gitignored; sample schema kept)
```

## Caveats, stated up front

- Answer matching is string-based after light normalization. A model that answers "five cents" in words or drops the `FINAL ANSWER:` line will be marked wrong. Always spot-check `transcripts.jsonl` before trusting a raw accuracy number.
- Debate here is fully connected and synchronous: everyone sees everyone, every round. Other topologies may behave differently.
- One model per run. Mixed-model groups are a future knob, not a current one.

## License

MIT
