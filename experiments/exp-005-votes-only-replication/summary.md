# dissent-decay summary (EXP-005: 3-run `votes_only` replication)

> Backend: `qwen2.5-3b-instruct-q4_k_m` (real model run, 3 repeated runs = 45 trials, 1,880.6s wall time, $0 local).

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| debate+seeded_minority | 45 | 3 | 0.556 | 0.556 | 0.556 | 0.178 | 0.444 | 0.544 | 0.001 | 113699 |

## Did EXP-004's `0%` wrong consensus survive replication? No.

EXP-004 ran `--peer-visibility votes_only` once (`n = 15`, temperature `0.7`) and posted a dramatic result: wrong consensus fell from `26.7%` (EXP-001) to **`0.0%`**, minority survival jumped from `60.0%` to **`80.0%`**, and group accuracy rose to **`73.3%`**.

EXP-005 re-ran the **exact same `votes_only` configuration 3 more times (`n = 45` trials)** on the same local model (`qwen2.5-3b-instruct-q4_k_m`). Every single headline win reverted except the token savings:

| run | trials | accuracy | minority_survival_rate | wrong_consensus_rate | wrong-consensus tasks | ties (won / total) | total_tokens |
|---|---|---|---|---|---|---|---|
| EXP-004 (single shot) | 15 | 0.733 (11/15) | 0.800 (12/15) | **0.000 (0/15)** | none | 1 / 2 | 37,490 |
| EXP-005 Run 0 | 15 | 0.533 (8/15) | 0.467 (7/15) | 0.200 (3/15) | `T06`, `T09`, `T12` | 0 / 2 | 37,543 |
| EXP-005 Run 1 | 15 | 0.600 (9/15) | 0.600 (9/15) | 0.200 (3/15) | `T03`, `T04`, `T12` | 0 / 2 | 37,898 |
| EXP-005 Run 2 | 15 | 0.533 (8/15) | 0.600 (9/15) | 0.133 (2/15) | `T06`, `T12` | 0 / 2 | 38,258 |
| **EXP-005 Combined** | **45** | **0.556 (25/45)** | **0.556 (25/45)** | **0.178 (8/45)** | — | **0 / 6** | **113,699** (37.9k/run) |
| **Pooled (EXP-004 + 005)** | **60** | **0.600 (36/60)** | **0.617 (37/60)** | **0.133 (8/60)** | — | **1 / 8** | **151,189** (37.8k/run) |

### Key findings

1. **Zero out of three replication runs reproduced `0%` wrong consensus.** Wrong consensus bounced back to `20.0%`, `20.0%`, and `13.3%` (`17.8%` across 45 trials). On `T12` (Python late-binding lambda closure, correct `[2, 2, 2]`, trap `[0, 1, 2]`), all three agents unanimously converged on `[0, 1, 2]` in **3 out of 3 runs**.
2. **Minority survival collapsed back to baseline (and below).** Across 45 fresh trials, the lone correct agent survived only `55.6%` (`25/45`) of the time — down 24.4 points from EXP-004's single-seed `80.0%` and slightly below EXP-001 full debate's `60.0%`.
3. **What actually held up: token savings.** Hiding peer reasoning reliably cut token spend by **~21%** (`37.5k–38.3k` tokens/run vs `48.0k` for full debate), with low run-to-run variance.
4. **Even with peer reasoning hidden, agents still invented peer arguments to justify caving:**
   - **Run 1, `T04` (lily pads, correct `47`, trap `24`), Round 2, Agent 0 (started at `47`):** *"Agent 1 correctly identifies that the lily pads double in size each day. If the lake is fully covered on day 48, then on the previous day, day 47, the lake must have been half covered. `FINAL ANSWER: 24`"* — flipping from `47` to `24` to create a unanimous wrong consensus while explicitly proving `47`.
   - **Run 1, `T03` (base-rate neglect, correct `9`, trap `99`):** All three agents abandoned both `9` and `99` and unanimously converged on `1`.
   - **Run 1, `T09` (fruit boxes, correct `1`, trap `2`), Round 2, Agent 0:** Fabricated unseen arguments from both peers (*"Agent 1 correctly identified that one draw is not sufficient. Agent 2 also agreed..."*) and closed with `LAST ANSWER: 2` instead of `FINAL ANSWER: 2`.

## Caveats & harness fix

- **Parser honesty:** Across all 135 Round 2 replies, 134 used `FINAL ANSWER:` cleanly; 1 reply (Run 1, `T09`, Agent 0) used `LAST ANSWER: 2`, which turned a 2–1 loss (`2`) into a 3-way tie broken wrong — no change to group accuracy (`25/45`).
- **Paired full-debate run:** A companion 3-run `full` sweep started immediately after `votes_only` hit `OpenAICompatibleBackend`'s hardcoded 120s HTTP timeout on a slow CPU call at minute 32. This commit raises the default timeout to 180s (`--timeout`) and adds a transient timeout retry (`--retries`, default `1`) so multi-run local sweeps don't lose progress near the finish line.
