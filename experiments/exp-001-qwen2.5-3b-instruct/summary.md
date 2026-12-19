# dissent-decay summary

> Backend: `qwen2.5-3b-instruct-q4_k_m` (real model run).

| condition | trials | runs | accuracy | minority_survival_rate | minority_wins_vote_rate | wrong_consensus_rate | flip_to_wrong_rate | flip_to_right_rate | run_variance | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|
| debate | 15 | 1 | 0.600 | n/a | n/a | 0.333 | 0.000 | 0.143 | 0.000 | 41655 |
| debate+seeded_minority | 15 | 1 | 0.667 | 0.600 | 0.667 | 0.267 | 0.400 | 0.633 | 0.000 | 47960 |
| independent_vote | 15 | 1 | 0.600 | n/a | n/a | 0.133 | 0.000 | 0.000 | 0.000 | 7893 |
| independent_vote+seeded_minority | 15 | 1 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0 |
| solo | 15 | 1 | 0.400 | n/a | n/a | 0.600 | 0.000 | 0.000 | 0.000 | 2694 |
