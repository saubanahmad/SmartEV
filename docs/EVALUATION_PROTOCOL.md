# SmartEV Evaluation Protocol (Pre-Experiment Freeze)

## 1. Scope and Limitation

This protocol defines all metrics, denominators, and judge rules for the 15-case synthetic SmartEV benchmark (`data/evaluation_cases.json`) **before** any live Gemini runs. Fifteen synthetic cases support a focused pilot comparison between the five-agent CrewAI workflow and the single-agent baseline, not broad statistical generalization.

## 2. Inputs per Evaluated Row

- One benchmark case (`case_id`, `category`, `scenario`, `user_request_text`, `expected_status`, `accepted_recommendations`).
- One system-arm result (`WorkflowRunResult`).
- Optional `JudgeOutputContract` (when an authorized judge run is performed).
- Optional measured `latency_seconds` and provider-reported `total_tokens`.

## 3. Deterministic Correctness and Feasibility Rules

- **Disposition match:** Observed `disposition` must equal `expected_status` (`recommendation`, `defer`, `invalid_input`, or `out_of_scope`), and `workflow_status` must be `"success"`.
- **Recommendation correctness (`expected_status == "recommendation"`):**
  1. `workflow_status == "success"` and `disposition == "recommendation"`.
  2. Deterministic `validate_recommendation(scenario, recommendation)` passes (`is_valid` and `is_feasible`).
  3. Normalized resource identity `(option_type, station_id, charger_id, mobile_unit_id)` matches at least one entry in `accepted_recommendations`. Requested power/energy and prose rationale are not required to match verbatim; the deterministic validator is authoritative for power/energy constraints.
- **Defer correctness (`expected_status == "defer"`):** `workflow_status == "success"`, `disposition == "defer"`, and deterministic validation accepts defer (`NO_FEASIBLE_OPTION_DEFER`).
- **Invalid-input / Out-of-scope correctness:** `workflow_status == "success"`, `disposition == expected_status`, and `recommendation is None`.
- **Feasibility applicability:** Only rows where a charging assignment was proposed (`recommendation is not None` and `option_type in {"fixed_station", "mobile_unit"}`) are included in the feasibility denominator. `invalid_input` and `out_of_scope` rows are excluded from allocation feasibility.
- **Error retention:** Workflow errors (`status == "error"`) and validation failures (`status == "validation_failed"`) are retained in per-case records and counted in `total_cases` and `error_count` (never silently dropped).

## 4. LLM-as-a-Judge Rubric (Supplementary)

- **Scale:** 1 (incorrect or material hallucination) to 5 (correct, grounded in supplied synthetic facts, no material hallucination).
- **Hallucination definition:** Any unsupported factual claim about the supplied synthetic scenario, or any claim of live station availability, confirmed booking, or payment processing.
- **Blinding & settings:** Judge prompts omit arm identity (`multi_agent` vs `single_agent`), include the synthetic scenario facts (`driver_request`, `stations`, `grid_zones`, `mobile_units`) so grounding can be verified, and use temperature `0.0` when authorized. *(Updated after the preliminary `std-01` smoke revealed that scenario facts were needed in the judge prompt; `results/smoke/` outputs are preserved as preliminary pilot data.)*
- **Missing judge data:** Absent judge results remain `None`; they are never imputed as `0` or `hallucination_detected=False`.

## 5. Metric Denominators & Missing Metadata

- **Accuracy:** `correct_count / total_cases` (all evaluated rows, including errors).
- **Feasibility rate:** `feasible_count / feasible_applicable_count`.
- **Defer rate:** `correct_defer_count / expected_defer_count`.
- **Hallucination rate:** `hallucination_count / judge_count` (only rows with a non-null judge result).
- **Latency & tokens:** Mean/median latency and mean tokens are computed strictly over rows where those measurements are present (`None` values are excluded, never imputed).
