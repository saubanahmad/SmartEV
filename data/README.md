# SmartEV Synthetic Data & 15-Case Benchmark

All scenarios and evaluation cases in this directory are **synthetic** and do not represent live station availability, real traffic, or real vehicle/driver data.

## Files

- `scenarios/sample_scenario.json`: Versioned synthetic scenario (`schema_version: 1.0.0`, `seed: 42`).
- `evaluation_cases.json`: 15 fixed evaluation cases (5 `standard`, 5 `boundary`, 5 `adversarial`) with pre-authored ground truth.

## Ground-Truth Preparation & Limitations

- Ground truth was authored directly from the synthetic scenario constraints and the deterministic validator (`src/smartev/validation.py`) and oracle (`src/smartev/oracle.py`) **before** any LLM outputs were generated.
- **Acceptable vs. Optimal:** When multiple options satisfy all hard constraints, all of them are included in `accepted_recommendations`. This benchmark evaluates **hard-constraint feasibility and acceptability**, not a single weighted "optimal" ranking.
- **Review status:** Cases were verified against deterministic rules; independent second-person review has not yet been performed.
