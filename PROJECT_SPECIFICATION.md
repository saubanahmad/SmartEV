# SmartEV Project Specification

**Status:** Phase 3 — offline CrewAI workflow construction and tests completed; live Gemini API calls awaiting separate authorization.

## 1. Project goal

SmartEV will be a small, research-oriented Python prototype that studies whether a coordinated set of specialized LLM agents can produce better constraint-aware electric-vehicle charging recommendations than a single-agent configuration when both use the same Gemini model, synthetic inputs, and Python data tools. Python code will enforce hard physical and resource constraints. The prototype is for controlled experiments, a console developer/experiment interface, and a required local Gradio web demo (Phase 6) for synthetic recommendations; it will not claim live station status or confirm real reservations.

## 2. Instructor requirements from *Lecture Final AM.docx*

The lecture frames the end product as a complete research paper based on a working system and actual experiments. Requirements relevant to this project are:

- Define the problem and gap, proposed solution, agent roles, architecture, communication workflow, technologies, dataset, and evaluation metrics.
- Build a working multi-agent system with at least three specialized agents. SmartEV proposes five.
- Use explicit roles, goals, tasks, agent communication/task delegation, and an evaluator/critic concept. Show that one agent's structured result is passed to another; role labels alone do not establish collaboration.
- Run a single-agent baseline on the same 15 queries as the multi-agent system: five standard, five boundary/unavailable, and five adversarial/out-of-scope cases, paired with independently verified ground truth.
- Evaluate outputs with an LLM-as-a-Judge using a defined 1–5 rubric and deterministic judge temperature where supported. Keep deterministic checks separate from judge scores.
- Record original outputs and actual results, including accuracy/pass rate, hallucination, latency and token usage. Analyze quality, overhead, limitations and unsuccessful experiments. Do not present example figures in the lecture as results.
- Document model/version and configuration, cite sources, protect API keys and private data, and report limitations.
- Deliver a paper with abstract, introduction, literature review, research gap/objectives, methodology, architecture, implementation, experimental setup, results/discussion, limitations, conclusion/future work, and references.
- Demonstrate a running system, agent communication, test cases and saved execution outputs. A simple console run is sufficient for the proposed initial scope.

The lecture explicitly says that tools and models are choices, and its CrewAI/Gemini examples are teaching guidance rather than the only allowable stack. Python, CrewAI and Gemini are fixed here because they are part of the student's stated requirements.

## 3. Proposed prototype requirements

### 3.1 Agent framework and interaction

- Python with CrewAI and Gemini API through environment-based credentials.
- Five specialized agents: Driver, Station, Grid, Mobile Charging, and Scheduling.
- A centralized, sequential orchestration workflow. Driver produces a validated request object; Station, Grid and Mobile agents produce typed state reports; Scheduling consumes those reports and returns a structured recommendation or defer result.
- Agent results will use explicit JSON/Pydantic-style schemas (exact library/version to be selected during implementation). The orchestration log will record task order, input/output contracts, model metadata and validation outcomes, while excluding secrets.
- Python functions provide equivalent read-only scenario/constraint tools to both experiment arms. LLM text is not authority for charger counts, power, energy, or feasibility.

### 3.2 Data and decision domain

Use small, versioned synthetic datasets for EV requests, stations/chargers, traffic or travel-time estimates, prices, grid capacity/load, and mobile charging units. The seed and scenario definitions must be fixed and exported so both systems receive equivalent information. Data are explicitly synthetic, not measured local or operator data.

Hard constraints to validate deterministically include input ranges and schema, station/connector availability, charging power versus grid headroom, any modeled traffic/reachability limit, and mobile unit availability/energy/service capacity. An invalid recommendation cannot be accepted as feasible. If no option is feasible, the valid outcome is a clear defer/no-feasible-option result. Recommendation means a simulated proposal, not a reservation.

### 3.3 Comparison and evaluation

- Experiment arms: (A) one general-purpose agent and (B) five specialized agents under CrewAI. Both use the same Gemini model/version, temperature and generation settings where applicable, the same 15 case inputs, the same scenario data, and equivalent read-only Python tools. The principal manipulated factor is role decomposition/orchestration. Record unavoidable call-count or prompt-length differences as treatment costs.
- Cases: 5 standard, 5 boundary/unavailable, 5 adversarial/out-of-scope. Ground truth and expected feasibility are authored from the scenario constraints before model outputs are generated; ideally a second person independently reviews them. Do not use either system output to define ground truth.
- Deterministic evaluation: schema validity, selected option/defer correctness against the accepted answer set, and hard-constraint feasibility. Define exact metric denominators before runs. Report recommendation accuracy and feasibility separately so a safe defer is distinguishable from a wrong assignment.
- LLM judge: use the same Gemini model family where possible, temperature 0, blinded/system-neutral response presentation, a fixed rubric from 1 (incorrect or material hallucination) to 5 (correct, grounded, and no material hallucination), and saved judge rationale/score. Treat this as a subjective supplementary measure, not a replacement for deterministic scoring. Preserve outputs for audit and disclose same-provider judge limitations.
- Report hallucination rate with a predeclared definition (unsupported factual claim about the supplied scenario or invented capability/availability), response time (wall clock; define inclusion of retries), and token usage (provider-reported if available, otherwise clearly labeled estimate). Include per-case rows and aggregate CSVs. Report API errors and missing measurements instead of silently dropping them.
- Fifteen cases are a focused prototype evaluation, not enough to claim broad statistical generalization. If stochastic repeats are run, declare the count and report variability; do not imply statistical significance without an appropriate design.

### 3.4 Demonstration and paper

- Required demo: console command to run one scenario and display structured agent outputs, recommendation, validator verdict and timing/usage when available, plus a simple local Gradio web interface as a required demonstration deliverable for synthetic recommendations.
- The local Gradio web interface must clearly label all results as simulated and must not imply live station availability, booking, payment, or real-world integration.
- Optional lightweight Python discrete-event/time-step simulation and FCFS baseline are secondary. The primary five-agent experiment compares recommendation behavior against the fair single-agent baseline. Do not conflate these comparisons.
- Paper source should be Overleaf-compatible LaTeX using an IEEE conference/journal template appropriate to course instructions. The supplied IEEE Transactions Word guide is a style reference, while `Alternativetemplate.txt` points to an Overleaf IEEE journal template. Final venue/page limits remain unspecified.
- Include actual outputs, CSVs, graphs and tables generated from the experiment. Do not fill tables with illustrative values. Do not state a research novelty claim unless literature evidence supports a narrowly phrased claim.

## 4. Scope exclusions for the initial prototype

No React/mobile app, authentication, database, FastAPI service, operator or vehicle APIs, live maps/traffic feeds, payment, booking, deployed cloud service, physical charging integration, training of a new model, or full-scale urban NetLogo model. These appear in the earlier product/architecture vision but are not needed for the requested research prototype. The console interface and a simple local Gradio web interface are the supported demonstration interfaces.

## 5. Document analysis and scope reconciliation

All files under `reference_docs` were read, including the two project PDFs, the instructor lecture, both SmartEV planning documents, the literature review, the article-format guide, its template link, and all eight supplied research-paper PDFs. The references provide domain background and candidate citations; they do not supply SmartEV experimental results.

- **`Lecture Final AM.docx` (controlling course requirements):** requires a working research system and paper, demonstrated multi-agent communication, experiments, same-15-query single-agent baseline, independent ground truth, LLM judge, actual measured outputs, ethics and protected credentials. Example result numbers in its sample table are explicitly illustrative and must not be copied as findings.
- **`2024-CS-206-197.pdf` (initial SmartEV architecture):** proposes layered app/API/database architecture, five agents, validator, simulation engine, shared state and FCFS. It supports the safety boundary between LLM proposals and deterministic constraints. Its full application stack is outside immediate scope; CrewAI and Gemini are selected over alternatives.
- **`SmartEV_Project_Level_Architecture.pdf`:** repeats the broad product and integration architecture and places simulation/validation/metrics at the core. The prototype retains that core concept but narrows presentation, persistence and external integration.
- **`SmartEV_Multi_Agent_Project_and_App_Explanation.docx`:** explains agent responsibilities, synthetic ABM, future customer/admin product, simulation state and risks. Its real-data, UI, account, reservation and payment concepts are future work; its structured roles, validator, synthetic-first approach, and honest recommendation wording are retained.
- **`EV_Charging_Literature_Review_Shorter_Paragraphs (1).docx`:** summarizes ten sources across grid coordination, driver choice/pricing, siting, capacity, queues, MARL and mobile charging. It identifies integrated driver/station/grid/mobile constraints as a gap but also says several supplied sources are previews/abstracts. Any paper claims must be limited to what full supplied source text supports; strengthen source checking before final citation.
- **`Alternativetemplate.txt`:** supplies an Overleaf IEEE journal template URL. Use a compatible LaTeX source as a paper deliverable, subject to instructor format/page limits.
- **`Transactions-template-and-instructions-on-how-to-create-your-article-formatted_4.docx`:** Word-oriented IEEE Transactions style/instruction reference. Relevant advice includes a stand-alone single-paragraph abstract, defined abbreviations, readable figures/tables and IEEE numbered references. It is not itself the LaTeX project template, and a Transactions journal format may not match course requirements.
- **Eight PDFs in `reference_docs/Papers`:** the corpus includes work on mobile charging (Chen et al., 2024), game-theoretic pricing (Jia Pok et al., 2025), grid congestion coordination and EV distribution integration (Hu et al., 2015/2016), low-voltage congestion (Overdevest, 2024 record/abstract), charging infrastructure siting (Sheppard et al., 2016 preview), partial charging and queues (Zhang et al., 2026), hierarchical Bayesian/capacity planning (Király et al., 2026), and state-aware multi-agent RL scheduling (Wang et al., 2026). Together these motivate domain dimensions, but study results are not transferable as SmartEV results. The literature review flags incomplete source copies for some works; cite only verified bibliographic and substantive details and disclose source limits.

### Conflicts and resolutions

| Earlier proposal/application vision | Final lecture and immediate objective | Resolution |
|---|---|---|
| Full customer/admin dashboards, mobile/web UI, FastAPI, database, authentication, WebSockets and external integrations | Working research prototype, agents, experiments, results and paper; no full app mandated | Defer product components; console demo and a simple local Gradio web interface (Phase 6) are the required demonstration interfaces. |
| Full ABM simulation with evolving queues, SoC and shared state plus FCFS | Lecture's exact 15-query LLM-system baseline is single-agent; user says lightweight simulation/FCFS may be secondary | Make controlled single-agent vs five-agent recommendation study primary; add FCFS/simulation only after primary evidence is working. |
| CrewAI or n8n; Gemini or OpenAI | User fixes Python, CrewAI and Gemini | Use CrewAI + Gemini. |
| Agents reason and propose allocations; validator checks them | LLM can hallucinate or violate physical constraints | Preserve deterministic Python validation and make it authoritative. |
| Proposed real-world app language can imply current availability/reservation | Synthetic data first; real operator data unavailable | Label all outputs simulated recommendations; no live-availability or reservation claims. |
| Broad literature gap may sound like a novelty claim | Instructor forbids fabricated claims and sources | Present the gap as motivation from the supplied review, verify citations, and make no novelty claim without additional evidence. |

## 6. Explicit assumptions requiring approval

1. “Ground-truth answer” means a pre-authored acceptable recommendation set or defer outcome derived from the synthetic case and deterministic rules, not a claim about an objectively best real-world choice.
2. The five specialized agents are all LLM-backed CrewAI agents; deterministic Python functions/tools perform exact calculations. If cost or API limits require a non-LLM role, that would need scope approval because it changes the interpretation of five AI agents.
3. One user request is evaluated per case against a fixed snapshot of the synthetic network. The optional simulation is a separate experiment and does not alter the 15-case benchmark.
4. Traffic is represented by synthetic travel-time/distance fields rather than a live traffic service.
5. A second independent reviewer for ground-truth cases is desirable but not guaranteed; if unavailable, document the authorship and rule-based verification procedure.
6. Gemini model identifier, CrewAI version, and API token accounting availability will be recorded at implementation time because provider options and interfaces can change.
7. The paper is an academic course paper in IEEE-style Overleaf LaTeX, not a promise of IEEE publication or acceptance.

## 7. Planned deliverables after approval

Source code and setup instructions; `.env.example` without credentials; versioned synthetic datasets and case/ground-truth files; console demonstration and a simple local Gradio web interface (Phase 6, not yet implemented); saved raw run logs; deterministic metrics and judge results; CSV exports; reproducible plotting script and figures; and IEEE-compatible Overleaf LaTeX manuscript source.
