# Persistent Development Instructions

These instructions apply to future work in this repository after the student approves the plan.

## Project purpose and boundaries

- Build the approved SmartEV research prototype in Python using CrewAI and Gemini.
- Keep the prototype understandable to a fifth-semester undergraduate: small modules, typed data contracts, clear names, short functions, and comments where a design choice is non-obvious.
- Follow `PROJECT_SPECIFICATION.md`. Do not silently expand into a commercial app, live integrations, or a full simulation platform. A simple local Gradio web interface is a required demonstration deliverable in Phase 6 (for synthetic recommendations only, with no auth, database, payments, or deployment).
- Treat all scenario values as synthetic unless a source and permission are explicitly documented. Never describe simulated station status as live or a recommendation as a confirmed booking.

## Agent and model rules

- Preserve five distinct responsibilities: Driver, Station, Grid, Mobile Charging, Scheduling.
- Use genuine CrewAI task handoffs with structured inputs/outputs. A downstream task must consume upstream structured results. Keep an inspectable trace of agent/task order and outputs.
- Use Gemini for both multi-agent and single-agent experimental arms. Keep model identifier and generation settings aligned; record unavoidable differences such as number of calls and prompt length.
- Give both arms equivalent scenario access and equivalent Python tools. Do not give only one arm a hidden source of facts or validator access.
- LLMs may interpret and rank options, but Python owns arithmetic, capacity accounting and hard feasibility. Validate all returned data before use. Never execute arbitrary code emitted by an LLM.
- Handle malformed output, timeouts, rate limits and provider errors explicitly. Do not silently convert failures to successful recommendations.

## Research integrity and reproducibility

- Never fabricate results, citations, dataset provenance, model capability, or claims of novelty.
- Keep the 15 evaluation cases and ground truths fixed before running either arm. Use independent rule-based checks and disclose how the accepted answer set was prepared.
- Run both configurations on identical cases and scenario snapshots. Save raw outputs and metadata, then derive CSV metrics from those logs with scripts.
- Define metric denominators and hallucination criteria in code/docs before the final run. Report deterministic correctness/feasibility separately from LLM-judge ratings.
- Keep the judge rubric fixed, use temperature 0 if supported, blind response identity where practical, and disclose same-model/provider bias. Preserve judge inputs/outputs for audit.
- Report latency and token values with measurement source, scope, retries and missing-value handling. Do not invent token counts if provider metadata is absent; label estimates.
- Keep runs reproducible with fixed data version, seeds and configuration. Document any stochastic repeats, errors, exclusions, and limitations. Do not claim significance without suitable analysis.
- Cite only sources actually checked. The supplied literature review identifies incomplete preview/abstract copies; verify details before using them as evidence.

## Security and configuration

- Read Gemini credentials only from environment variables (for example, `GEMINI_API_KEY`) via a local `.env` ignored by version control.
- Commit only a placeholder `.env.example`. Never print, log, commit, or include secrets in paper artifacts, exception traces, screenshots, or test fixtures.
- Avoid storing personal or real vehicle/location data; the approved initial dataset is synthetic.

## Code and artifact organization

- Keep reusable domain models, data loading, agents, orchestration, validation, evaluation, simulation (if approved), CLI and plotting in separate small modules.
- Prefer JSON/CSV for inspectable datasets and experiment records. Include schema/version metadata and stable identifiers.
- Make outputs deterministic where feasible. Separate model-generated rationale from numeric metrics and validator decisions.
- Keep generated experimental artifacts distinct from source data and label all results with run configuration.
- Paper tables and graphs must be generated from actual run exports. Never hand-enter illustrative numbers as findings.

## Verification and scope control

- Follow the acceptance criteria in `IMPLEMENTATION_PLAN.md`.
- Offline tests and local deterministic validation are authorized during development without asking for per-test approval. Prefer small unit tests for deterministic validation/data metrics and contract checks for data models.
- Do not call external APIs (such as Gemini) or incur model cost without separate authorization for that work. Do not publish, deploy, or share a public demo unless separately authorized.
- Ask for clarification only when an unresolved decision changes the approved research question, evaluation fairness, data rights, model, or major deliverables; otherwise use the documented assumptions and record the choice.
