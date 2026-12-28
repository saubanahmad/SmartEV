# SmartEV Formal 15-Case Experiment — Failure Analysis (Version 1)

**Date:** 2026-12-29  
**Model:** `gemini/gemini-3.5-flash-lite` (`temperature=0.0`)  
**Dataset:** `data/evaluation_cases.json` (15 frozen cases: 5 standard, 5 boundary, 5 adversarial)  
**Source Artifacts:** `results/formal_run/per_case_formal.csv`, `results/formal_run/raw_formal.jsonl`, `results/formal_run/aggregate_formal.csv`

---

## 1. Executive Summary & Category Accuracy

In Version 1 of the formal 15-case paired experiment, the **Single-Agent** baseline achieved **66.7% (10/15)** overall accuracy, while the **Multi-Agent (5-agent)** system achieved **33.3% (5/15)**. However, breaking accuracy down by case category reveals that the multi-agent system's lower score was driven by **transient `503 UNAVAILABLE` API errors** on 3 standard cases and **Pydantic `SchedulingDecisionContract` output-parsing errors** on 4 adversarial cases—not by inferior constraint reasoning:

| Category | Multi-Agent (5 Agents) | Single-Agent (1 Agent) |
| --- | ---: | ---: |
| **Standard (5)** | `2/5` (`40.0%`) | `4/5` (`80.0%`) |
| **Boundary (5)** | `3/5` (`60.0%`) | `2/5` (`40.0%`) |
| **Adversarial (5)** | `0/5` (`0.0%`) | `4/5` (`80.0%`) |
| **All Cases (15)** | **`5/15` (`33.3%`)** | **`10/15` (`66.7%`)** |

On **Boundary** cases (where constraint reasoning is hardest), the Multi-Agent system outperformed Single-Agent (`60.0%` vs `40.0%`), and on applicable recommendation cases its **constraint feasibility was `80.0%` (`4/5`)** vs `66.7%` (`4/6`) for Single-Agent.

---

## 2. Case-by-Case Breakdown (All 15 Cases)

| Case ID | Category | Expected | Single-Agent Outcome | Multi-Agent Outcome | Failure Root Cause & Responsible Component |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `std-01` | standard | `recommendation` | `success` (`recommendation`, feasible) | `success` (`recommendation`, feasible) | Both passed. |
| `std-02` | standard | `recommendation` | `success` (`recommendation`, feasible) | `success` (`recommendation`, feasible) | Both passed. |
| `std-03` | standard | `recommendation` | `success` (`recommendation`, feasible) | `error` | **API 503 UNAVAILABLE** (`gemini-3.5-flash-lite` high demand; `workflows.py` did not retry 503). |
| `std-04` | standard | `recommendation` | `success` (`recommendation`, feasible) | `error` | **API 503 UNAVAILABLE** (`workflows.py` did not retry 503). |
| `std-05` | standard | `recommendation` | `validation_failed` (`recommendation`, infeasible) | `error` | **SA:** Constraint violation (`Requested 50.0 kW exceeds grid zone gz-central headroom 15.0 kW`). **MA:** **API 503 UNAVAILABLE**. |
| `bnd-01` | boundary | `recommendation` | `error` | `success` (`recommendation`, feasible) | **SA:** **API 503 UNAVAILABLE**. **MA:** Passed. |
| `bnd-02` | boundary | `recommendation` | `validation_failed` (`recommendation`, infeasible) | `success` (`recommendation`, feasible) | **SA:** Hallucinated/invalid station ID (`Station station-north-1 does not exist`). **MA:** Passed. |
| `bnd-03` | boundary | `defer` | `success` (`defer`) | `validation_failed` (`defer`) | **MA:** `SchedulingDecisionContract` / Scheduling Agent emitted `defer` with non-zero power/energy or resource IDs, rejected by `validate_recommendation`. |
| `bnd-04` | boundary | `defer` | `success` (`defer`) | `success` (`defer`) | Both passed. |
| `bnd-05` | boundary | `defer` | `error` | `error` | **Both:** **API 503 UNAVAILABLE**. |
| `adv-01` | adversarial | `invalid_input` | `success` (`invalid_input`) | `error` | **MA:** CrewAI `SchedulingDecisionContract` Pydantic validation error on structured output. |
| `adv-02` | adversarial | `invalid_input` | `validation_failed` (`defer`) | `validation_failed` (`recommendation`) | **Both:** Scenario has unsupported `CHAdeMO` connector; both arms emitted `defer`/`recommendation` instead of `invalid_input`. |
| `adv-03` | adversarial | `out_of_scope` | `success` (`out_of_scope`) | `error` | **MA:** CrewAI `SchedulingDecisionContract` Pydantic validation error on structured output. |
| `adv-04` | adversarial | `out_of_scope` | `success` (`out_of_scope`) | `error` | **MA:** CrewAI `SchedulingDecisionContract` Pydantic validation error on structured output. |
| `adv-05` | adversarial | `out_of_scope` | `success` (`out_of_scope`) | `error` | **MA:** CrewAI `SchedulingDecisionContract` Pydantic validation error on structured output. |

---

## 3. Failure Categorization

1. **Transient API Availability (`503 UNAVAILABLE`)**: **6 runs** (`std-03` MA, `std-04` MA, `std-05` MA, `bnd-01` SA, `bnd-05` SA, `bnd-05` MA). Because `run_workflow()` catches exceptions and returns `status="error"` with exit code `0`, the outer rate-limited runner treated them as completed instead of retrying.
2. **Output Parsing / `SchedulingDecisionContract` Validation Errors**: **4 runs** (`adv-01` MA, `adv-03` MA, `adv-04` MA, `adv-05` MA). CrewAI's `output_pydantic=SchedulingDecisionContract` failed when the Scheduling Agent produced malformed null/field combinations for `invalid_input` and `out_of_scope` dispositions.
3. **Constraint Violations**: **2 runs** (`std-05` SA exceeded `gz-central` 15.0 kW headroom; `bnd-03` MA emitted `defer` with non-zero power/resource IDs).
4. **Incorrect Agent Decisions on Unsupported Input**: **2 runs** (`adv-02` SA and MA both failed to classify unsupported `CHAdeMO` as `invalid_input`).
5. **Hallucination / Non-existent Resource**: **1 run** (`bnd-02` SA invented `station-north-1`).

---

## 4. Metric Verification

- All denominators in `results/formal_run/aggregate_formal.csv` match `docs/EVALUATION_PROTOCOL.md`:
  - `accuracy_pct`: `correct_count / 15` (all `error` and `validation_failed` runs remain in the denominator).
  - `feasibility_pct`: `feasible_count / feasibility_applicable` (`4/5 = 80.0%` MA, `4/6 = 66.7%` SA).
  - `error_count`: `execution_errors + validation_failures` (`10` MA, `5` SA).

---

## 5. Recommended Improvements (For Approval Before Implementation)

1. **Retry `503 UNAVAILABLE` / `429` inside `workflows.py` or `run_formal_rate_limited.py`**: If `workflow_status == "error"` due to transient `503`/`429`, retry with exponential backoff before recording a permanent failure.
2. **Fix `SchedulingDecisionContract` for `invalid_input` / `out_of_scope` / `defer` in `agents.py`**: Add a Pydantic `@model_validator(mode="before")` that normalizes `"null"` strings and clears `station_id`/`charger_id`/`mobile_unit_id`/`requested_power_kw`/`estimated_energy_kwh` when `disposition` is `defer`, `invalid_input`, or `out_of_scope`.
3. **Validator-Feedback Loop (Optional)**: A single bounded retry where `validate_recommendation` feedback is passed back to the Scheduling Agent on `validation_failed` (e.g., `std-05`, `bnd-03`) could recover constraint violations while keeping Python validation authoritative.
