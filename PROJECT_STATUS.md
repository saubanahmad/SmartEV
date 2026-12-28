# SmartEV Project Status

## Current Project Phase

Phase 6: Map-Centered & Benchmark Gradio Web Demo Implemented Offline (All offline modules & 59 tests complete; live Gemini 15-case experiment, interactive browser verification, and IEEE paper pending).

## Completed Tasks

- Updated `PROJECT_SPECIFICATION.md`, `IMPLEMENTATION_PLAN.md`, and `AGENTS.md` to reflect approved status and offline test authorization.
- Created `pyproject.toml`, `.gitignore`, `.env.example`, and `README.md`.
- Implemented typed domain models in `src/smartev/models.py` and deterministic scenario loading/generation in `src/smartev/data.py` with `data/scenarios/sample_scenario.json` (`schema_version: 1.0.0`, `is_synthetic: true`, `seed: 42`).
- Implemented and hardened deterministic validation in `src/smartev/validation.py` (rejecting non-finite values, blank/duplicate IDs, invalid direct-construction statuses/slots, unsupported/non-string connector types outside `{"CCS2", "Type2"}`, and conflicting recommendation fields).
- Implemented read-only scenario lookup tools in `src/smartev/tools.py`.
- Implemented deterministic baseline oracle in `src/smartev/oracle.py`.
- Created the 15-case synthetic benchmark in `data/evaluation_cases.json` (5 `standard`, 5 `boundary`, 5 `adversarial`) and documented ground-truth preparation in `data/README.md`.
- Pinned `crewai==1.15.55` and `pydantic==2.12.4` in `pyproject.toml`.
- Added `build_crewai_tools` in `src/smartev/agents.py` and `build_crewai_crew` in `src/smartev/workflows.py` so real CrewAI `Agent` instances receive their bound read-only tools.
- Extended `run_workflow` in `src/smartev/workflows.py` to parse `CrewOutput` (`.pydantic` and `.raw` JSON) while preserving deterministic `validate_recommendation` checks.
- Reconciled `README.md` and `IMPLEMENTATION_PLAN.md` (removed duplicate Phase 6 text) with the required local Gradio web interface in Phase 6.
- Added explicit `user_request_text` input to both multi-agent and single-agent workflows in `src/smartev/workflows.py` and structured answer dispositions (`recommendation`, `defer`, `invalid_input`, `out_of_scope`) in `src/smartev/agents.py`.
- Updated `PROJECT_SPECIFICATION.md` planned deliverables to include the required local Gradio web interface (Phase 6, not yet implemented).
- Froze pre-experiment metric definitions, denominators, and judge rubric in `docs/EVALUATION_PROTOCOL.md`.
- Implemented deterministic per-case evaluation, aggregate metrics (without imputing missing judge/latency/token values), and paired workflow input preparation in `src/smartev/evaluation.py`.
- Implemented blinded LLM-as-a-Judge prompt builder, rubric, and `JudgeOutputContract` in `src/smartev/judge.py`.
- Implemented paired experiment runner, dry-run CLI (`python -m smartev.experiment`), sanitized `agent_trace` and `total_tokens` capture, and CSV/JSONL exports in `src/smartev/experiment.py` and `src/smartev/workflows.py`.
- Implemented the local Gradio web demo (`src/smartev/app.py`) with persistent synthetic-data labeling, safe missing-key handling, and `share=False` local launch.
- Declared optional `web = ["gradio>=5.0,<6.0"]` dependency in `pyproject.toml` and documented local launch in `README.md`.
- Fixed blank-query handling in `src/smartev/app.py` (`handle_demo_submit` now returns `status="invalid_input"` without invoking the runner).
- Installed and pinned `gradio==5.50.0` (and `pydantic==2.12.3`) in `pyproject.toml`; verified `build_gradio_app()` constructs a `gradio.Blocks` object without launching a server.
- Installed `google-genai==1.65.0` (`pip install -e ".[gemini]"`).
- Added `call_gemini_judge` in `src/smartev/judge.py` (temperature `0.0`, `JudgeOutputContract`, lazy SDK import), `max_iter=3`/`max_retry_limit=0` in `src/smartev/workflows.py`, and `--case-id` filtering in `src/smartev/experiment.py` (defaulting to `results/smoke/`).
- Wired `call_gemini_judge` into `src/smartev/experiment.py` live CLI path (using matched model, 1 judge call per arm) and rejected empty `--case-id` selections.
- Distinguished `estimated_min_workflow_task_calls` from `estimated_judge_calls` in `dry_run_experiment`.
- Added `test_mocked_live_cli_wires_one_case_and_two_judge_calls` in `tests/test_experiment.py`; ran full 47-test offline suite.
- Reviewed preliminary `std-01` smoke run (`results/smoke/raw_exp-5171ff69.jsonl`, `gemini/gemini-3.5-flash-lite`): 1 case, 2 arms, 2 judge records; both arms failed deterministic validation (`multi_agent` emitted `"mobile_unit_id": "null"`, `single_agent` exceeded `gz-central` 15 kW headroom). This preliminary run is not part of the 15-case experiment.
- Fixed `"null"`/`"none"`/blank string normalization in `SchedulingDecisionContract` (`src/smartev/agents.py`) and added synthetic scenario facts to `build_judge_prompt` (`src/smartev/judge.py`, documented in `docs/EVALUATION_PROTOCOL.md`).
- Extended `src/smartev/app.py` with Scenario Source selector (`Benchmark case` with `Standard`/`Boundary`/`Adversarial`/`Sample` category filtering vs `Custom synthetic case` with non-code form/table controls, `build_custom_scenario`, and `handle_custom_submit` validating via `validate_scenario` before any model call).
- Implemented the **Map-Centered Interactive Demo** (`data/demo_city.json`, `src/smartev/map_models.py`, `src/smartev/routing.py`, `src/smartev/map_dashboard.py`, `docs/MAP_DEMO_ASSUMPTIONS.md`, and primary tab in `src/smartev/app.py`) comparing Route A (Dijkstra nearest-station baseline) vs Route B (SmartEV 5-agent workflow) on one immutable synthetic snapshot, with self-contained offline SVG pan/zoom/popup rendering inside `<iframe srcdoc="...">`.
- Synchronized `map_st_dd` and its override fields on preset/EV changes in `src/smartev/app.py` (`get_preset_override_values`) so `"Nearest station congested"` selects the actual congested nearest station (`st-hali` for `ev-lahore-1`).
- Extended `test_station_and_grid_overrides_affect_scenario_and_routes` in `tests/test_map_routing_and_dashboard.py` to assert the captured `Scenario` passed to the workflow reflects station/grid overrides; ran full 59-test offline suite.

## Pending Tasks

- Phase 5 (live execution): Run paired 15-case Gemini experiment, LLM-as-a-Judge, and generate actual result CSVs, tables, and plots (requires separate authorization).
- Phase 6 (interactive verification): Install `.[web]` and verify local Gradio UI interactively.
- Phase 7: IEEE-compatible Overleaf LaTeX paper.

## Important Architecture Decisions

- Used Python standard library `dataclasses` and `math.isfinite` for domain contracts and validation to keep the offline foundation dependency-free.
- Separated `validate_scenario` (schema/range/reference checks) from `validate_recommendation` (hard feasibility checks) with stable reason codes.
- Explicit `defer` is only marked feasible when no feasible fixed-station or mobile-unit option exists in the scenario.

## Files Created or Modified

- Created/modified in Task 7: `src/smartev/judge.py`, `src/smartev/workflows.py`, `src/smartev/experiment.py`, `tests/test_experiment.py`, `artifacts/reports/junit_report.xml`, `artifacts/reports/execution_log.md`, `PROJECT_STATUS.md`
- Previously created/modified in Task 1 & 1a: `PROJECT_SPECIFICATION.md`, `IMPLEMENTATION_PLAN.md`, `AGENTS.md`, `pyproject.toml`, `.gitignore`, `.env.example`, `README.md`, `src/smartev/__init__.py`, `src/smartev/models.py`, `src/smartev/data.py`, `data/scenarios/sample_scenario.json`

## Test Results

- `pytest -v --junitxml=artifacts/reports/junit_report.xml` (2026-12-28T19:33:00.855015+05:00): **59 passed, 0 failed, 0 skipped, 26 warnings in 9.84s** (Python 3.13.9, pytest 8.4.2, pydantic 2.12.3, crewai 1.15.55, gradio 5.50.0, google-genai 1.65.0).

## Known Issues

- `crewai==1.15.55` emits 20 `DeprecationWarning` messages during offline `Agent`/`Crew` construction, and `fastapi`/`typer` emit 3 `DeprecationWarning` messages during `gradio==5.50.0` `Blocks` construction (23 warnings total).
- Optional Gemini provider (`google-genai~=1.65.0`, declared under `[project.optional-dependencies] gemini` in `pyproject.toml`) is not installed yet; it will be needed when live Gemini API calls are authorized in Phase 5.

## Outstanding Research Questions

- The 15-case benchmark (`data/evaluation_cases.json`) and independent ground-truth review remain pending for Phase 4.

## Next Recommended Task

Request authorization for live Gemini Phase 5 paired experiments (after installing `.[gemini]`), or install `.[web]` to interactively verify the local Gradio demo.
