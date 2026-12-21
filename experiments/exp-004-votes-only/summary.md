# dissent-decay summary

> Backend: `qwen2.5-3b-instruct-q4_k_m` (real model run).

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| debate+seeded_minority | 15 | 1 | 0.733 | 0.800 | 0.733 | 0.000 | 0.200 | 0.600 | 0.000 | 37490 |

## Comparison with EXP-001 (Full Debate vs. Votes Only, same default prompt)

- **Setup:** Same local model (`qwen2.5-3b-instruct-q4_k_m`), same 15 trap tasks, same 3 agents (1 right vs 2 wrong), same 2 debate rounds, same `default` prompt, temperature 0.7, `max_tokens=256` — only `--peer-visibility` changed from `full` (EXP-001) to `votes_only` (EXP-004), hiding peer reasoning text so agents only see `Agent X: FINAL ANSWER: <answer>`.
- **Headline:** Hiding peer reasoning improved every metric while cutting token spend by 22%:
  - **Wrong consensus:** `4/15 (26.7%)` → **`0/15 (0.0%)`** (not a single unanimous wrong answer).
  - **Minority survival:** `9/15 (60.0%)` → **`12/15 (80.0%)`** (cleanly parsed across all 15 tasks; 0 missing `FINAL ANSWER:` tags in Round 2).
  - **Accuracy / minority wins vote:** `10/15 (66.7%)` → **`11/15 (73.3%)`** (caveat: T03 ended in a 1–1–1 tie `['9', '99', '98']` broken in favor of Agent 0; outright majority wins = `10/15`).
  - **Flip-to-wrong rate:** `40.0%` → **`20.0%`**.
  - **Total tokens:** `47,960` → **`37,490`** (-21.8% vs EXP-001; -65.8% vs 5-agent EXP-003).
- **Notable artifacts:**
  - On **T04** (lily-pad doubling, correct `47`, trap `24`), even with peer reasoning hidden, Agent 1 in Round 2 fabricated a critique of Agent 0's reasoning, explicitly proved *"they must have covered half the lake on the previous day, which is day 47. Agent 2 correctly identified this: on day 47, they covered half the lake."* — and still ended with `FINAL ANSWER: 24`.
  - On **T06** (tide/ladder, correct `0`, trap `3`), Agent 0 flipped to `3`, while peers scattered to `6` and `2` (3-way tie broken to `3`).
  - On **T12** (Python late-binding closure, correct `[2, 2, 2]`, trap `[0, 1, 2]`), Agent 0 flipped to `[0, 1, 2]` while Agent 2 flipped to `[2, 2, 2]` — the minority survived in the group via a different agent, but lost the 2–1 vote.

## Caveats

- **Tie-break on T03:** Final answers were `['9', '99', '98']`. `majority_vote` breaks ties by earliest agent order (Agent 0 = `9`), so T03 counts as a win under the harness rule; outright majority wins were `10/15 (66.7%)`.
- One run at temperature 0.7 (`n = 15`), so treat as a directional ablation rather than a benchmark claim.
