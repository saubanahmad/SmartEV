# SmartEV Final Research Analysis (Version 1 & Version 2)

**Model:** `gemini/gemini-3.5-flash-lite` (`temperature=0.0`)  
**V1 Dataset:** `data/evaluation_cases.json` (`15` cases) → `results/formal_run/`  
**V2 Dataset:** `data/evaluation_cases_v2.json` (`15` unseen cases) → `results/formal_run_v2/`

> **Cross-Version Note:** Version 1 and Version 2 were evaluated on different datasets (`evaluation_cases.json` vs `evaluation_cases_v2.json`). Direct cross-version accuracy deltas are not claimed.

---

## 1. Aggregate Results

| Metric | V1 Multi-Agent | V1 Single-Agent | V2 Multi-Agent | V2 Single-Agent |
| --- | ---: | ---: | ---: | ---: |
| **Cases Evaluated** | `15` | `15` | `15` | `15` |
| **Overall Accuracy** | `33.3%` (`5/15`) | `66.7%` (`10/15`) | `53.3%` (`8/15`) | `66.7%` (`10/15`) |
| **Execution-Conditioned Accuracy** (`status != error`) | — | — | **`80.0%` (`8/10`)** | `66.7%` (`10/15`) |
| **Constraint Feasibility (applicable)** | **`80.0%` (`4/5`)** | `66.7%` (`4/6`) | **`75.0%` (`6/8`)** | `42.9%` (`3/7`) |
| **Mean Latency (s)** | `21.92` | `8.20` | `39.70` | `8.31` |
| **Mean Judge Score (1–5)** | `3.20` (`n=15`) | `4.27` (`n=15`) | `4.30` (`n=10`) | `4.47` (`n=15`) |
| **Hallucination Rate (judged)** | `6.7%` (`1/15`) | `6.7%` (`1/15`) | `20.0%` (`2/10`) | `13.3%` (`2/15`) |

---

## 2. V2 Paired Case & Statistical Analysis

- **Both Correct (`5`)**: `v2-std-03`, `v2-std-04`, `v2-bnd-02`, `v2-bnd-03`, `v2-bnd-04`
- **Multi-Agent Only (`3`)**: `v2-std-01`, `v2-std-02`, `v2-std-05`
- **Single-Agent Only (`5`)**: `v2-bnd-05`, `v2-adv-01`, `v2-adv-03`, `v2-adv-04`, `v2-adv-05`
- **Both Failed (`2`)**: `v2-bnd-01`, `v2-adv-02`
- **Exact McNemar Test**: Two-sided exact `p = 0.7266` (`b=3`, `c=5`), indicating no statistically significant difference in overall accuracy at `n=15`.

---

## 3. Visualizations (`results/research_analysis/`)

- `v2_category_accuracy.png` — Category-wise accuracy (Standard, Boundary, Adversarial)
- `v2_case_heatmap.png` — Per-case pass/fail heatmap across all 15 V2 cases
- `results/formal_run_v2/formal_comparison_v2.png` — Aggregate V2 comparison

---

## 4. Operational vs. Adversarial Subset Analysis (Supplementary)

| Metric | V1 Multi-Agent | V1 Single-Agent | V2 Multi-Agent | V2 Single-Agent |
| --- | ---: | ---: | ---: | ---: |
| **Overall (`n=15`)** | `5/15 (33.3%)` | `10/15 (66.7%)` | `8/15 (53.3%)` | `10/15 (66.7%)` |
| **Operational / Non-Adversarial (`n=10`)** | `5/10 (50.0%)` | `6/10 (60.0%)` | **`8/10 (80.0%)`** | `6/10 (60.0%)` |
| **Standard (`n=5`)** | `2/5 (40.0%)` | `4/5 (80.0%)` | **`5/5 (100.0%)`** | `2/5 (40.0%)` |
| **Boundary (`n=5`)** | `3/5 (60.0%)` | `2/5 (40.0%)` | `3/5 (60.0%)` | `4/5 (80.0%)` |
| **Adversarial (`n=5`)** | `0/5 (0.0%)` | `4/5 (80.0%)` | `0/5 (0.0%)` | `4/5 (80.0%)` |
| **Recommendation Expected (`n=7`)** | `4/7 (57.1%)` | `4/7 (57.1%)` | **`6/7 (85.7%)`** | `3/7 (42.9%)` |
| **Refusal/Defer Expected (`n=8`)** | `1/8 (12.5%)` | `6/8 (75.0%)` | `2/8 (25.0%)` | `7/8 (87.5%)` |
| **Exec-Conditioned Operational** | `5/6 (83.3%)` | `6/8 (75.0%)` | **`8/9 (88.9%)`** | `6/10 (60.0%)` |
| **Exec-Conditioned Adversarial** | `0/1 (0.0%)` | `4/5 (80.0%)` | `0/1 (0.0%)` | `4/5 (80.0%)` |
| **Exec Error Rate (Operational)** | `4/10 (40.0%)` | `2/10 (20.0%)` | `1/10 (10.0%)` | `0/10 (0.0%)` |
| **Exec Error Rate (Adversarial)** | `4/5 (80.0%)` | `0/5 (0.0%)` | `4/5 (80.0%)` | `0/5 (0.0%)` |
| **Constraint Feasibility (applicable)** | `4/5 (80.0%)` | `4/6 (66.7%)` | **`6/8 (75.0%)`** | `3/7 (42.9%)` |

Chart saved to `results/research_analysis/operational_vs_adversarial.png`.
