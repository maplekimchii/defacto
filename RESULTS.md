# Results

BABE test split from newsChecker (`data/processed/test.parquet`, seed 42).
Binary: 312 sentences. Opinion: 263 (49 rows labelled `unknown` dropped).

| Task | Metric | Local (DeBERTa-v3-base) | Jev, plain | Jev, bias types | Claude, plain | Claude, bias types |
|---|---|---|---|---|---|---|
| Biased vs non-biased | macro F1 | 0.857 | 0.873 | 0.860 | 0.851 | 0.858 |
| | biased F1 | 0.873 | 0.888 | 0.878 | 0.865 | 0.871 |
| | accuracy | 0.859 | 0.875 | 0.862 | 0.853 | 0.859 |
| Factual / somewhat / opinionated | macro F1 | **0.757** | 0.681 | 0.683 | n/a | n/a |
| | F1 factual / somewhat / opinionated | 0.860 / 0.628 / 0.781 | | | | |
| | accuracy | 0.776 | 0.684 | 0.688 | n/a | n/a |

"plain" defines bias in one line (loaded language, partisan framing, dismissive labels,
emotional appeals). "bias types" defines it with the six types in `factsfirst/biases.py`
(loaded wording, sensationalism, opinion as fact, unsupported claim, name-calling, mind
reading). BABE's labels are mostly about word choice, so a detector that also catches
framing can score lower here while catching real bias; read this table with the demo
articles, not instead of them.

Local binary model: `models/exp1_binary` (matches newsChecker's
`results/binary_exp1_binary_1796669075.json`). Local opinion model:
`models/exp2_opinion/checkpoint-393` (epoch 3; full training ran out of memory on MPS).
Threshold for "biased": probability ≥ 0.5.

Jev is `jev-1.13.0`; Claude is `claude-opus-5-5` through OpenRouter; both run 2026-12-08 with no
training on BABE. On binary bias the three engines tie: with 312 sentences a gap under about
0.04 is noise. The bias-type list does not change the score (Jev −0.013, Claude +0.007). On
opinion labels the local model leads Jev by 0.07. BABE is public, so Jev or Claude may have
seen it in training.

To rerun: `uv run --env-file .env python -m factsfirst.baseline --engine jev|claude --criteria plain|types`
(writes `results/baseline_<engine>_<criteria>_<timestamp>.json`;
raw replies cached in `results/raw/`).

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

## Article lean from text (outlet names hidden)

Baly et al. 2020 (AllSides article labels), media split: test articles come from outlets absent
from training. 300 test articles sampled with seed 42. Claude (`claude-opus-5-5`) reads the
article with outlet names removed (`factsfirst/lean.py`) and scores two axes; the mean decides
left, centre or right, and "no signal" counts as centre. Run 2026-12-09.

| | Accuracy |
|---|---|
| Baly et al. BERT, media split | 36.8% |
| Baly et al. best model (triplet loss), media split | 51.4% |
| defacto lean, zero-shot, outlet hidden | **57.0%** (macro recall 61.8%) |

| Truth \ predicted | left | centre | right |
|---|---|---|---|
| left (103) | 42 | 61 | 0 |
| centre (65) | 5 | 60 | 0 |
| right (132) | 2 | 61 | 69 |

- When it says left or right it matches the label 111 times out of 118 (94%); it called a
  right-labelled article left twice and never the reverse.
- Almost every miss is "centre" for an article from a left- or right-rated outlet. The labels
  are the outlet's rating applied to each article, so a straight news report from a partisan
  outlet counts as a miss here. That is the behaviour we want, and it caps this score.
- The Baly numbers are from their paper, not rerun by us. The dataset is public, so Claude may
  have seen it in training.
- The economic and social axes have no ground truth; only the collapsed label is checked.

To rerun: `uv run --env-file .env python -m factsfirst.leancheck --n 300`
(writes `results/lean_baly_<timestamp>.json`; articles and replies cached in `results/raw/`).
