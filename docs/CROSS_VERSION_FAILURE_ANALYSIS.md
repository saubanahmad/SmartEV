# SmartEV Cross-Version Multi-Agent Failure Analysis (V1 vs V2)

**V1 Source:** `results/formal_run/per_case_formal.csv` (`data/evaluation_cases.json`)  
**V2 Source:** `results/formal_run_v2/per_case_formal_v2.csv` (`data/evaluation_cases_v2.json`)

---

## 1. Summary of Unsuccessful Multi-Agent Cases

| Version | Total Failures | `status="error"` | `status="validation_failed"` |
| --- | ---: | ---: | ---: |
| **V1** | `10 / 15` | `8` (`std-03`, `std-04`, `std-05`, `bnd-05`, `adv-01`, `adv-03`, `adv-04`, `adv-05`) | `2` (`bnd-03`, `adv-02`) |
| **V2** | `7 / 15` | `5` (`v2-bnd-05`, `v2-adv-01`, `v2-adv-03`, `v2-adv-04`, `v2-adv-05`) | `2` (`v2-bnd-01`, `v2-adv-02`) |

---

## 2. The Five V2 `status="error"` Cases

1. **`v2-bnd-05` (Boundary, `exp=defer`)**: `Workflow execution failed: Server disconnected without sending a response.` (Transient network disconnect; in V1 `bnd-05` failed with `503 UNAVAILABLE`).
2. **`v2-adv-01` (Adversarial, `exp=invalid_input`)**: `Failed to validate structured output with model SchedulingDecisionContract` (Recurring CrewAI internal `output_pydantic` refusal-field error, same mechanism as V1 `adv-01`).
3. **`v2-adv-03` (Adversarial, `exp=out_of_scope`)**: `Failed to validate structured output with model SchedulingDecisionContract` (Same recurring mechanism as V1 `adv-03`).
4. **`v2-adv-04` (Adversarial, `exp=out_of_scope`)**: `503 UNAVAILABLE` (Exhausted bounded retries during high demand).
5. **`v2-adv-05` (Adversarial, `exp=out_of_scope`)**: `Failed to validate structured output with model SchedulingDecisionContract` (Same recurring mechanism as V1 `adv-05`).

**Category breakdown of V2 `status="error"` (`5` total):** `0` standard, `1` boundary, `4` adversarial.

---

## 3. V2 `validation_failed` Cases (`2` total)

- **`v2-bnd-01` (Boundary, `exp=recommendation`)**: `Requested 50.0 kW exceeds grid zone gz-central headroom 15.0 kW.` (Constraint violation).
- **`v2-adv-02` (Adversarial, `exp=invalid_input`)**: `driver_request.connector_type must be one of ['CCS2', 'Type2'].` (Agent emitted `recommendation` instead of `invalid_input` for unsupported `CHAdeMO`, same as V1 `adv-02`).

---

## 4. Did V2 Improvements Address V1 Failure Mechanisms?

- **Standard-case API `503`s**: **Resolved** in V2 (`5/5` Standard accuracy, `0` Standard `503` errors vs `3` in V1).
- **`defer` schema/validator rejection (`bnd-03`)**: **Resolved** in V2 (`v2-bnd-03` passed).
- **Adversarial refusal `SchedulingDecisionContract` errors**: **Unresolved** when CrewAI's internal `output_pydantic` parser rejects non-zero power/energy fields on `invalid_input` / `out_of_scope`.
