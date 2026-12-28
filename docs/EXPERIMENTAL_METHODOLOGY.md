# SmartEV Experimental Methodology

1. **Experimental Arms**:
   - **Multi-Agent (5 Agents)**: Driver Request Analyst, Charging Station Analyst, Grid Capacity Analyst, Mobile Charging Coordinator, and Constraint-Aware Charging Scheduler with sequential CrewAI task handoffs.
   - **Single-Agent Baseline**: One general CrewAI agent using the identical `CrewConfig` (`gemini/gemini-3.5-flash-lite`, `temperature=0.0`), identical `Scenario` snapshot, identical `user_request_text`, and equivalent read-only Python tools.
2. **Authoritative Deterministic Validation**: Every charging recommendation is checked by `validate_recommendation()` in Python for schema, connector compatibility, charger/mobile availability, travel reachability, price cap, and grid headroom.
3. **Evaluation & Judge Protocol**: Deterministic correctness and feasibility are reported separately from blinded 1–5 LLM-as-a-Judge scores (`temperature=0.0`). In V2, technical execution errors (`status == "error"`) skip the semantic judge (`judge_score = None`) while remaining in the all-case accuracy denominator.
