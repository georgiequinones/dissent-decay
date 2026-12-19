# dissent-decay summary

> Backend: `qwen2.5-3b-instruct-q4_k_m` (real model run).

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| debate+seeded_minority | 15 | 1 | 0.667 | 0.733 | 0.667 | 0.133 | 0.267 | 0.667 | 0.000 | 53059 |

## Parser caveat

Agent 0 on T03 kept the correct answer in prose ("the probability is 9%") but ended with a truncated "FINAL" instead of `FINAL ANSWER: 9`. The parser stored that sentence, so `minority_survived` is recorded as false.

Parsed minority survival: 11/15 = 73.3%. Reading that T03 reply as 9%: 12/15 = 80.0%. Group accuracy is unaffected, because the majority vote was already 9.

Compared with EXP-001 `debate+seeded_minority` on the same model and tasks: parsed survival 9/15 = 60.0%, wrong consensus 4/15 = 26.7% → 2/15 = 13.3%, minority wins vote unchanged at 10/15 = 66.7%. One run, temperature 0.7, so this is a small-sample comparison.
