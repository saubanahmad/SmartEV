# SmartEV

**SmartEV: A Constraint-Aware Multi-Agent AI Framework for Intelligent Electric Vehicle Charging Recommendations**

> **Current Phase:** Phase 6–7 preparation — Offline modules, `google-genai==1.65.0`, `gradio==5.50.0`, and the **Map-Centered Interactive Demo** are implemented and verified offline (59 passing tests). A preliminary 1-case `std-01` smoke run (`results/smoke/`) was completed; the full 15-case experiment and interactive browser verification remain pending.

## Setup

1. Create and activate a Python 3.11+ environment.
2. Install the package with dev/test dependencies (no Gemini API calls required):

```bash
pip install -e ".[dev]"
```

3. For future live Gemini runs (Phase 5+, when separately authorized), install the optional Gemini provider dependency:

```bash
pip install -e ".[gemini]"
```

4. `src/smartev/workflows.py` reads `GEMINI_API_KEY` (and optional `SMARTEV_GEMINI_MODEL`) directly from your process environment. `.env.example` is a reference template only and is **not** auto-loaded. Set `GEMINI_API_KEY` in your shell before authorized live runs. Setting a key alone does not authorize or trigger API calls.

## Offline Usage

Load and validate the sample synthetic scenario without network access or API keys:

```bash
python -c "from smartev import load_scenario, validate_scenario; s = load_scenario('data/scenarios/sample_scenario.json'); print(s.scenario_id, validate_scenario(s))"
```

Run the offline test suite:

```bash
pytest -v
```

Preview the paired experiment plan (safe dry-run, no model calls):

```bash
python -m smartev.experiment
```

## Premium React + FastAPI Control Center (New)

Launch the redesigned React + TypeScript + Tailwind + Leaflet control center (served by FastAPI on `http://127.0.0.1:8000`):

```bash
python -m smartev.api
```

*(For frontend development: `cd frontend && npm run dev`.)*

## Local Gradio Web Demo (Legacy / Secondary)

Install the optional web dependency and launch the local Gradio interface (includes the **Map-Centered Interactive Demo** comparing Route A nearest-station vs Route B SmartEV, plus the **Benchmark & Custom Case Runner** tab; no public sharing):

```bash
pip install -e ".[web]"
python -m smartev.app
```

## Planned Demonstration Interfaces (Phase 6)

- **Console interface:** Developer and experiment CLI for running scenarios and inspecting structured outputs.
- **Local Gradio web interface:** Required lightweight demo front end for synthetic recommendations, clearly labeled as simulated (no authentication, database, payments, or live station integration).
