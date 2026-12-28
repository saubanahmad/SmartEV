# SmartEV Version 2 Improvements

**Date:** 2026-12-29  
**Baseline:** Version 1 (`results/formal_run/`, `docs/FORMAL_FAILURE_ANALYSIS.md`)

## 1. Summary of V1 → V2 Changes

1. **Structured Output Reliability (`src/smartev/agents.py`)**:
   - Added `"option_type"` to `SchedulingDecisionContract._normalize_null_strings` (`mode="before"`) so literal `"null"` / `"none"` / `""` strings emitted by LLMs for `invalid_input`, `out_of_scope`, or `defer` dispositions normalize cleanly to `None` without silently repairing genuinely contradictory recommendations.
2. **Symmetric Transient API Retry (`src/smartev/workflows.py`)**:
   - Added bounded retry (up to 2 retries with exponential backoff) in `run_workflow()` for transient `503 UNAVAILABLE` and `429 RESOURCE_EXHAUSTED` errors, applied identically to both `multi_agent` and `single_agent` arms and recorded in `metadata["api_retries"]`.
3. **Offline Regression Tests (`tests/test_v2_reliability.py`)**:
   - Added unit tests for `"null"` `option_type` normalization on refusal dispositions and transient `503` retry recovery.

## 2. Unseen-Case Evaluation Plan

Because the original 15 cases (`data/evaluation_cases.json`) informed V2 fixes, any future V2 benchmark comparison should use a **separate, unseen 15-case synthetic test set** (5 standard, 5 boundary, 5 adversarial) with equivalent rate-limiting (~120+ minimum API calls across 30 workflow runs + 30 judge calls).

## 3. Additional V2 Components Completed

4. **Bounded Validator-Feedback Mechanism (`src/smartev/workflows.py`)**:
   - On `multi_agent` `validation_failed`, `run_workflow()` performs 1 bounded correction attempt with the exact `validation.reason_codes`, `validation.messages`, and rejected recommendation appended to the Scheduling Agent's prompt.
   - Records `first_attempt_feasible`, `correction_attempted`, `correction_succeeded`, `original_recommendation`, and `corrected_recommendation` in `metadata`.
5. **Version Control Limitation**:
   - `git commit` could not be run because the workspace is not a Git repository; Version 1 outputs remain preserved on disk under `results/formal_run/`.
6. **Unseen 15-Case Dataset (`data/evaluation_cases_v2.json`)**:
   - Created 15 unseen case IDs (`v2-std-01`..`05`, `v2-bnd-01`..`05`, `v2-adv-01`..`05`) preserving `data/evaluation_cases.json` untouched.
   - Estimated API usage for a full V2 paired run: `30` workflow runs (`90` minimum task calls + up to `15` validator-feedback retries) + `30` judge calls = **`120–135` minimum calls**.
