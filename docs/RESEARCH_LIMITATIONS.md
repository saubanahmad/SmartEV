# SmartEV Research Limitations

1. **Small Pilot Sample Size (`n=15` per version)**: With 15 cases (5 standard, 5 boundary, 5 adversarial), statistical power is limited (McNemar exact `p = 0.7266` in V2). Findings are pilot-level observations, not broad generalizations.
2. **Synthetic Scenarios**: All EVs, stations, chargers, grid zones, mobile units, and Lahore map coordinates are synthetic. No live station availability, booking, or real-time traffic is used.
3. **Free-Tier API Rate Limits (15 RPM)**: `gemini-3.5-flash-lite` Free Tier enforces 15 RPM, requiring 90-second inter-case cooldowns and increasing wall-clock latency when retries occur.
4. **CrewAI Internal `output_pydantic` Coupling**: In 5-agent runs on refusal/defer cases, CrewAI's internal `call_llm_and_parse` sometimes raises `ValueError` before returning to `run_workflow()`.
5. **Same-Provider LLM-as-a-Judge**: Both system arms and the blinded judge use `gemini/gemini-3.5-flash-lite`, introducing potential same-model/provider bias.
