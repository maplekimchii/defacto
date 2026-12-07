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
