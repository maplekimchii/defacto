# Results

BABE test split from newsChecker (`data/processed/test.parquet`, seed 42).
Binary: 312 sentences. Opinion: 263 (49 rows labelled `unknown` dropped).

| Task | Metric | Local (DeBERTa-v3-base) | Jev (`jev-1.13.0`) |
|---|---|---|---|
| Biased vs non-biased | macro F1 | **0.857** | pending key |
| | biased F1 | 0.873 | pending key |
| | accuracy | 0.859 | pending key |
| Factual / somewhat / opinionated | macro F1 | **0.757** | pending key |
| | F1 factual / somewhat / opinionated | 0.860 / 0.628 / 0.781 | pending key |
| | accuracy | 0.776 | pending key |

Local binary model: `models/exp1_binary` (matches newsChecker's
`results/binary_exp1_binary_1796669075.json`). Local opinion model:
`models/exp2_opinion/checkpoint-393` (epoch 3; full training ran out of memory on MPS).
Threshold for "biased": probability ≥ 0.5.

To fill the Jev column: `TYPESAFE_API_KEY=... uv run python -m factsfirst.baseline_jev`
(writes `results/baseline_jev_<timestamp>.json`; raw replies cached in `results/raw/`).

## Outlet holdout (does the binary model learn outlets instead of bias?)

For each outlet with at least 50 sentences, a binary model (3 epochs) is trained without that
outlet, then scored on the held-out outlet and on a same-size in-distribution test set.
Gap = in-distribution macro F1 minus held-out macro F1; 95% bootstrap interval.
newsChecker `results/ablation_outlet_1796676067.json`, outlet names merged first.

| Held-out outlet | Sentences | In-distribution F1 | Held-out F1 | Gap [95% CI] | p |
|---|---|---|---|---|---|
| Alternet | 612 | 0.872 | 0.815 | 0.058 [0.013, 0.108] | 0.012 |
| Breitbart | 738 | 0.854 | 0.785 | 0.068 [0.027, 0.111] | 0.002 |
| Daily Beast | 102 | 0.831 | 0.891 | -0.060 [-0.159, 0.033] | 0.226 |
| Federalist | 285 | 0.877 | 0.818 | 0.059 [-0.006, 0.138] | 0.084 |
| Fox News | 218 | 0.846 | 0.770 | 0.076 [0.001, 0.156] | 0.048 |
| HuffPost | 98 | 0.918 | 0.820 | 0.098 [-0.006, 0.191] | 0.060 |
| MSNBC | 222 | 0.895 | 0.796 | 0.099 [0.031, 0.164] | 0.002 |
| Reuters | 623 | 0.834 | 0.699 | 0.135 [0.074, 0.197] | <0.001 |
| USA Today | 158 | 0.896 | 0.767 | 0.129 [0.037, 0.224] | 0.006 |
| **Mean (9 folds)** | | **0.869** | **0.796** | **0.074** (sd 0.057) | 5 of 9 < 0.05 |

Reading: on an outlet it never saw, the model drops about 7 F1 points on average (0.87 to
0.80), so part of what it learned is outlet style, but it still scores 0.70–0.89 on every
unseen outlet. The largest drop is Reuters (0.135), the most neutral wire copy in BABE:
"unseen outlet" costs most where the house style is least like the training mix. This is
the case for Jev as a second engine: a model that never trained on BABE's outlets.

Run note: the first run ran out of GPU memory on fold 7 (MSNBC); a resume script reused the
six saved fold models and trained the last three with the same config.
