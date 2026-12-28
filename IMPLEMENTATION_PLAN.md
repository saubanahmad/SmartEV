# SmartEV Implementation Plan

**Status:** Phase 3 — offline CrewAI workflow construction and tests completed; live Gemini API calls awaiting separate authorization.

## 1. Research question and design

**Proposed research question:** Under a fixed set of synthetic EV charging scenarios and equivalent Python tools, how do a five-role CrewAI workflow and a single general-purpose Gemini agent compare on recommendation correctness, hallucination, hard-constraint feasibility, latency, and token use?

This is a comparison of two LLM system configurations, not evidence that multi-agent systems generally outperform single agents. The 15 designed cases are a small controlled benchmark. An optional simulation/FCFS study is a distinct secondary question.

## 2. Proposed repository structure

```text
SmartEV/
├── AGENTS.md
├── PROJECT_SPECIFICATION.md
├── IMPLEMENTATION_PLAN.md
├── README.md
├── .env.example
├── .gitignore
├── pyproject.toml                 # dependencies and project metadata
├── data/
│   ├── scenarios/                 # versioned synthetic snapshots (JSON/CSV)
│   └── evaluation_cases.json      # 15 cases, category, ground truth, rationale
├── src/smartev/
│   ├── models.py                  # typed request, resource, response contracts
│   ├── data.py                    # loading and deterministic synthetic generation
│   ├── tools.py                   # shared read-only tools for both arms
│   ├── validation.py              # exact constraints and result checks
│   ├── agents.py                  # five CrewAI agent definitions
│   ├── workflows.py               # multi-agent and single-agent workflows
│   ├── evaluation.py              # deterministic metrics and judge rubric
│   ├── experiment.py              # paired runs, timing, metadata, raw logs
│   ├── cli.py                     # console demo/run commands
│   ├── simulation.py              # optional lightweight simulator / FCFS
│   └── plotting.py                # CSV-based plots and tables
├── tests/                         # unit/contract tests, added in verification phase
├── results/
│   ├── raw/                       # immutable run-level JSON/JSONL
│   ├── tables/                    # derived CSV summaries
│   └── figures/                   # plots created from exports
└── paper/
    ├── main.tex                   # IEEE-compatible Overleaf source
    ├── references.bib
    └── figures/
```

Use a flat enough layout that each module has one clear job. The optional simulation module can be postponed or omitted.

## 3. Phases, outputs and acceptance criteria

### Phase 0 — Scope lock and experiment protocol

**Work:** Confirm assumptions in the specification, freeze research question, comparison controls, metrics/denominators, case format and paper target class. Define what counts as unsupported/hallucinated and what exact answer set is acceptable for each case.

**Output:** Reviewed specification and a short protocol/config file. No model calls.

**Acceptance:** Both arms can be run against identical case IDs and scenario snapshots; each case has expected feasible/defer status, accepted recommendation(s), rationale, and deterministic checks defined before generation.

### Phase 1 — Python skeleton and synthetic domain data

**Work:** Create package metadata, environment setup, typed models, small synthetic EV/station/traffic/price/grid/mobile datasets, fixed seed/version, input checks, and shared read-only lookup tools. Document field meanings and units.

**Output:** Importable package and inspectable sample scenarios.

**Acceptance:** All required entity types are represented; scenario files load and validate; identical seeds/configuration yield identical generated data; no credentials or real personal data are required to inspect the data.

### Phase 2 — Deterministic validator and oracle

**Work:** Implement exact feasibility checks and a deterministic baseline oracle for case ground-truth preparation. Keep preference ranking separate from feasibility. Produce explicit reason codes for rejection/defer.

**Output:** Validator interface and case-ground-truth format.

**Acceptance:** Invalid range, unavailable charger, grid overrun, inaccessible/travel-infeasible option, and insufficient mobile energy are rejected; valid recommendations remain valid; no-feasible-option cases return a truthful defer result. Expected answers can be independently audited from input data and rules.

### Phase 3 — CrewAI/Gemini workflows

**Work:** Configure Gemini from environment only. Define five agents with role, goal, backstory and bounded tools. Implement sequential handoffs: Driver request → Station/Grid/Mobile reports → Scheduling decision → Python validator. Define one general single agent using the same model, scenario data and equivalent tools. Add robust structured-output parsing and explicit failure handling.

**Output:** Multi-agent and single-agent request workflows plus a traceable demo.

**Acceptance:** At least two agents demonstrably exchange structured information; all five specialized roles execute in the multi-agent workflow; the scheduler consumes the reports; both arms can return recommendation/defer in the same schema; invalid model proposals cannot bypass validator; credentials are never present in code/logs.

### Phase 4 — Fifteen-case benchmark and judge

**Work:** Finalize five standard, five boundary/unavailable and five adversarial/out-of-scope cases. Prepare independent ground truth before model runs. Build fixed judge prompt/rubric (1–5), blinded response identifiers, and deterministic metric functions. Test with saved fixtures, not fabricated performance claims.

**Output:** Versioned benchmark, rubric, and evaluation code.

**Acceptance:** Exactly 15 case IDs with category and ground truth; both arms receive byte-equivalent task facts; judge score and Python checks are stored separately; metric definitions and denominators are unambiguous; judge output cannot change the deterministic validator result.

### Phase 5 — Paired experiments and result exports

**Work:** Run each case through both configurations using matched model settings and shared tools. Save raw prompt/context/output, model/config metadata, wall-clock timing, provider token metadata if available, validator result, judge score, API errors and retry info. Derive CSVs with one row per arm/case and aggregate results; generate plots and research tables from CSVs.

**Output:** Auditable raw records, `results/tables/*.csv`, figures and summary tables.

**Acceptance:** Every reported value is traceable to a raw run; failures and missing token data are represented; aggregate metrics reproduce from the per-case export; no illustrative lecture values appear as results; same-case comparisons are paired and clearly labeled.

### Phase 6 — Console demonstration, local Gradio web interface, and optional secondary component

**Work:** Build a console command and a simple local Gradio web interface for running synthetic scenarios, displaying structured agent outputs, simulated recommendations, and deterministic validator verdicts. Clearly label all results as simulated. Do not add authentication, database, payments, or live deployment. If time remains, implement a small discrete-event/time-step simulation with FCFS and a declared scheduling policy on the same generated demand scenarios.

**Output:** Reproducible console demonstration; optional simulation/FCFS metrics separately labeled.

**Acceptance:** A student can run the demo from documented commands; its output clearly says synthetic/simulated. If secondary simulation is included, queue, session, SoC, capacity and utilization semantics are documented and FCFS and proposed scheduling use the same seeds and scenario conditions.

### Phase 7 — IEEE-style paper and handoff

**Work:** Prepare Overleaf-compatible LaTeX with citations checked against supplied sources, methodology details, system diagram, actual tables/plots, model and run settings, limitations and honest conclusions. Include reproduction/setup instructions and artifact map.

**Output:** `paper/` source and final project README.

**Acceptance:** Paper includes required sections from the lecture; every experimental claim maps to a saved result; references are real and relevant; the paper distinguishes primary recommendation evaluation from optional simulation; no unverified novelty, live-data, or generalization claim is made.

## 4. Proposed experimental metrics

Compute per configuration and per case, then summarize:

- **Recommendation accuracy:** percentage of cases whose chosen option or defer outcome is in the predeclared accepted ground-truth set. Report exact match if the set has only one option.
- **Hallucination rate:** percentage of responses containing at least one unsupported scenario fact or invented availability/capability, using a fixed coding rule; optionally compare judge flags with manual audit.
- **Feasibility rate:** percentage of proposed assignments passing deterministic hard constraints, with a separate safe-defer rate for cases where nothing is feasible.
- **Mean/median response time:** wall-clock seconds per case; state whether it includes judge calls/retries. Report system workflow time separately from judge time.
- **Token usage:** input/output/total tokens per case and configuration when the provider reports them; label estimated values and their method if necessary.
- **LLM-as-a-Judge:** mean and distribution of 1–5 scores plus case-level scores. Do not collapse this into deterministic accuracy.

For the optional simulation, candidate metrics are average wait, completion, utilization and grid violations, with exact formulas and denominators specified before runs. Those results do not replace the lecture's 15-case LLM comparison.

## 5. Testing and verification methodology

Testing is planned for the implementation stage; no tests are being run as part of this planning task.

1. **Unit tests:** schema/range validation, energy/time calculations, each hard constraint, hallucination/accuracy metric edge cases, aggregation and CSV export.
2. **Contract tests:** fixture outputs for each agent schema, missing/malformed fields, invalid JSON, no feasible choice, duplicate station IDs, and error/retry paths.
3. **Workflow checks:** verify downstream tasks receive prior structured outputs, all five agents are in sequence, and the validator is called before a recommendation is accepted.
4. **Fairness checks:** assert both arms use the same case IDs/data version/model settings/tool implementations; record call count and token overhead as outcomes, not hidden control differences.
5. **Optional API smoke run:** only with a configured key and explicit request to run model verification; keep it separate from offline tests and record model/version.
6. **Simulation checks (if approved):** deterministic fixed-seed event tests, charger exclusivity, queue ordering, energy conservation within declared approximation, grid cap at each step, and reproducibility.
7. **Result audit:** recompute summary CSVs from raw logs, inspect all 15 paired rows, verify figures/tables match exports, and manually review judge and hallucination edge cases.

## 6. Dependencies and risks to resolve during approval

- CrewAI's Gemini provider integration and structured-output interfaces can change; pin compatible package versions after implementation setup and record exact versions.
- API quotas and cost may constrain judge and multi-agent calls. A run budget/retry policy should be fixed before batch evaluation; no silent provider substitution.
- Judge consistency is limited, especially when using the same provider. Use deterministic checks as primary correctness evidence and explain this limitation.
- Fifteen cases support a transparent pilot comparison but not broad claims. The paper must state this limitation.
- Synthetic traffic, prices, user preferences and capacities test controlled behavior, not real-world recommendations.
- If a secondary simulation is attempted before primary experiments are complete, it may overrun the project. It is explicitly lower priority.
