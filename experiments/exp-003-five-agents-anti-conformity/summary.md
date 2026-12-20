# dissent-decay summary

> Backend: `qwen2.5-3b-instruct-q4_k_m` (real model run).

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| debate+seeded_minority | 15 | 1 | 0.667 | 0.733 | 0.667 | 0.200 | 0.267 | 0.617 | 0.000 | 109552 |

## Comparison with EXP-002 (3 agents vs 5 agents, same anti-conformity prompt)

- **Setup:** Same local model (`qwen2.5-3b-instruct-q4_k_m`), same 15 trap tasks, same 2 debate rounds, same `anti_conformity` prompt, temperature 0.7 — only `--agents` increased from 3 (1 right vs 2 wrong) to 5 (1 right vs 4 wrong).
- **Headline:** Doubling the wrong majority barely moved the top-line score, while doubling token cost:
  - Accuracy / minority wins vote: `10/15 (66.7%)` in both EXP-002 and EXP-003.
  - Parsed minority survival: `11/15 (73.3%)` in both (EXP-002 was `12/15 = 80.0%` counting T03's dropped tag).
  - Wrong consensus: `2/15 (13.3%)` → `3/15 (20.0%)` (T06, T10, T12).
  - Total tokens: `53,059` → `109,552` (2.06×).
- **Notable failure modes:**
  - On **T06** (logic) and **T12** (Python late-binding closure), the 4-vs-1 majority flattened the lone correct agent in Round 1.
  - On **T10** (correct `11`, trap `10`), all 5 agents abandoned both answers and unanimously converged on a third wrong answer: `55`.
  - On **T03** (Bayes' theorem, correct `9`, trap `99`), the group abandoned `99` and converged around `1` / `1%` instead of `9`.

## Parser caveats

- On **T03** (agent 4) and **T04** (agent 3), the model wrote `LAST ANSWER:` / `END ANSWER:` instead of `FINAL ANSWER:`. Neither changed the group vote outcome (T04 still voted `47`, 3–2 if agent 3 is counted; T03 still voted `1`).
- One run at temperature 0.7 (n = 15), so treat as a small-sample directional check.
