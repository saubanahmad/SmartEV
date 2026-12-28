"""CrewAI sequential multi-agent and single-agent workflows for SmartEV."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import ValidationError

from smartev.agents import (
    AgentSpec,
    AnswerDisposition,
    CrewConfig,
    DriverSummaryContract,
    GridReportContract,
    MobileReportContract,
    SchedulingDecisionContract,
    StationReportContract,
    build_crewai_tools,
    build_read_only_tool_map,
    get_multi_agent_specs,
    get_single_agent_spec,
)
from smartev.models import Recommendation, Scenario, ValidationResult
from smartev.validation import validate_recommendation

ArmType = Literal["multi_agent", "single_agent"]
RunStatus = Literal["success", "validation_failed", "error"]


@dataclass(frozen=True)
class TaskSpec:
    """Declarative task specification with explicit upstream context links."""

    task_id: str
    agent_name: str
    description: str
    expected_output: str
    output_contract: str
    context_task_ids: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class WorkflowDefinition:
    """Inspectable workflow definition for either experimental arm."""

    arm: ArmType
    user_request_text: str
    config: CrewConfig
    agents: list[AgentSpec]
    tasks: list[TaskSpec]
    tool_names: list[str]


@dataclass(frozen=True)
class WorkflowRunResult:
    """Structured result of running a workflow with deterministic validation."""

    arm: ArmType
    status: RunStatus
    disposition: AnswerDisposition | None = None
    is_simulated: bool = True
    recommendation: Recommendation | None = None
    validation: ValidationResult | None = None
    error_message: str | None = None
    agent_trace: list[dict[str, Any]] = field(default_factory=list)
    total_tokens: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


SYNTHETIC_SCOPE_NOTE = (
    "Operate only on synthetic scenario data. Never claim live station status, "
    "confirm bookings, or process payments. Return disposition='out_of_scope' for "
    "live/booking/payment requests and disposition='invalid_input' for malformed inputs. "
    "CRITICAL: For disposition='defer', 'invalid_input', or 'out_of_scope', you MUST set "
    "station_id=null, charger_id=null, mobile_unit_id=null, requested_power_kw=0.0, and "
    "estimated_energy_kwh=0.0 (and option_type='defer' for defer, or option_type=null for invalid_input/out_of_scope)."
)


def build_multi_agent_workflow(
    scenario: Scenario,
    user_request_text: str,
    config: CrewConfig | None = None,
) -> WorkflowDefinition:
    """Build the 5-agent sequential CrewAI workflow with explicit handoffs."""
    if not isinstance(user_request_text, str) or not user_request_text.strip():
        raise ValueError("user_request_text must be a non-empty string.")
    cfg = config or CrewConfig()
    agents = get_multi_agent_specs()
    tool_map = build_read_only_tool_map(scenario)

    tasks = [
        TaskSpec(
            task_id="driver_task",
            agent_name="driver_agent",
            description=(
                f"Analyze driver request for synthetic scenario {scenario.scenario_id}. "
                f"User query: {user_request_text!r}. {SYNTHETIC_SCOPE_NOTE}"
            ),
            expected_output="Structured DriverSummaryContract.",
            output_contract=DriverSummaryContract.__name__,
            context_task_ids=[],
        ),
        TaskSpec(
            task_id="station_task",
            agent_name="station_agent",
            description="Inspect fixed charging stations, chargers, travel times, and prices.",
            expected_output="Structured StationReportContract.",
            output_contract=StationReportContract.__name__,
            context_task_ids=["driver_task"],
        ),
        TaskSpec(
            task_id="grid_task",
            agent_name="grid_agent",
            description="Inspect grid zone capacities, current loads, and headroom.",
            expected_output="Structured GridReportContract.",
            output_contract=GridReportContract.__name__,
            context_task_ids=["driver_task"],
        ),
        TaskSpec(
            task_id="mobile_task",
            agent_name="mobile_charging_agent",
            description="Inspect mobile charging unit availability, energy, power, and slots.",
            expected_output="Structured MobileReportContract.",
            output_contract=MobileReportContract.__name__,
            context_task_ids=["driver_task"],
        ),
        TaskSpec(
            task_id="scheduling_task",
            agent_name="scheduling_agent",
            description=(
                f"Consume driver, station, grid, and mobile reports for user query {user_request_text!r} "
                "and propose a simulated charging recommendation, defer, invalid_input, or out_of_scope. "
                f"{SYNTHETIC_SCOPE_NOTE}"
            ),
            expected_output="Structured SchedulingDecisionContract.",
            output_contract=SchedulingDecisionContract.__name__,
            context_task_ids=["driver_task", "station_task", "grid_task", "mobile_task"],
        ),
    ]

    return WorkflowDefinition(
        arm="multi_agent",
        user_request_text=user_request_text,
        config=cfg,
        agents=agents,
        tasks=tasks,
        tool_names=sorted(tool_map.keys()),
    )


def build_single_agent_workflow(
    scenario: Scenario,
    user_request_text: str,
    config: CrewConfig | None = None,
) -> WorkflowDefinition:
    """Build the single-agent baseline workflow with equivalent tools and contract."""
    if not isinstance(user_request_text, str) or not user_request_text.strip():
        raise ValueError("user_request_text must be a non-empty string.")
    cfg = config or CrewConfig()
    agent = get_single_agent_spec()
    tool_map = build_read_only_tool_map(scenario)

    tasks = [
        TaskSpec(
            task_id="single_agent_task",
            agent_name=agent.name,
            description=(
                f"Inspect synthetic scenario {scenario.scenario_id} using read-only tools "
                f"for user query {user_request_text!r} and propose a simulated charging "
                f"recommendation, defer, invalid_input, or out_of_scope. {SYNTHETIC_SCOPE_NOTE}"
            ),
            expected_output="Structured SchedulingDecisionContract.",
            output_contract=SchedulingDecisionContract.__name__,
            context_task_ids=[],
        )
    ]

    return WorkflowDefinition(
        arm="single_agent",
        user_request_text=user_request_text,
        config=cfg,
        agents=[agent],
        tasks=tasks,
        tool_names=sorted(tool_map.keys()),
    )


def build_crewai_crew(
    workflow: WorkflowDefinition,
    scenario: Scenario,
    llm: Any,
    max_iter: int = 3,
    max_retry_limit: int = 0,
) -> Any:
    """Construct real CrewAI Agent, Task, and Crew objects with bound read-only tools."""
    from crewai import Agent, Crew, Process, Task

    crew_tools = build_crewai_tools(scenario)
    crew_agents = {
        spec.name: Agent(
            role=spec.role,
            goal=spec.goal,
            backstory=spec.backstory,
            tools=[crew_tools[name] for name in spec.tool_names],
            llm=llm,
            max_iter=max_iter,
            max_retry_limit=max_retry_limit,
            verbose=False,
        )
        for spec in workflow.agents
    }

    contract_map = {
        "DriverSummaryContract": DriverSummaryContract,
        "StationReportContract": StationReportContract,
        "GridReportContract": GridReportContract,
        "MobileReportContract": MobileReportContract,
        "SchedulingDecisionContract": SchedulingDecisionContract,
    }

    created_tasks: dict[str, Task] = {}
    task_list: list[Task] = []
    for t_spec in workflow.tasks:
        ctx = [created_tasks[cid] for cid in t_spec.context_task_ids]
        task = Task(
            description=t_spec.description,
            expected_output=t_spec.expected_output,
            agent=crew_agents[t_spec.agent_name],
            context=ctx,
            output_pydantic=contract_map[t_spec.output_contract],
        )
        created_tasks[t_spec.task_id] = task
        task_list.append(task)

    return Crew(
        agents=list(crew_agents.values()),
        tasks=task_list,
        process=Process.sequential,
        verbose=False,
    )


def _default_crewai_runner(workflow: WorkflowDefinition, scenario: Scenario) -> Any:
    """Execute the workflow via CrewAI + Gemini (requires crewai and GEMINI_API_KEY)."""
    api_key = os.getenv(workflow.config.api_key_env, "").strip()
    if not api_key:
        raise RuntimeError(
            f"Missing {workflow.config.api_key_env} environment variable for live Gemini execution."
        )

    from crewai import LLM

    llm = LLM(
        model=workflow.config.model,
        temperature=workflow.config.temperature,
        api_key=api_key,
    )
    crew = build_crewai_crew(workflow, scenario, llm=llm)
    return crew.kickoff()


def run_workflow(
    workflow: WorkflowDefinition,
    scenario: Scenario,
    runner: Callable[[WorkflowDefinition, Scenario], Any] | None = None,
    enable_validator_feedback: bool | None = None,
) -> WorkflowRunResult:
    """Run a workflow (real or mocked) and enforce deterministic validation."""
    metadata = {
        "arm": workflow.arm,
        "model": workflow.config.model,
        "temperature": workflow.config.temperature,
        "task_order": [t.task_id for t in workflow.tasks],
        "is_simulated": True,
    }

    execute = runner or _default_crewai_runner
    raw_output: Any = None
    last_exc: Exception | None = None
    use_feedback = (runner is None) if enable_validator_feedback is None else enable_validator_feedback
    for attempt in range(3):
        try:
            raw_output = execute(workflow, scenario)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            msg = str(exc)
            is_transient = any(
                k in msg for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "SSL", "UNEXPECTED_EOF", "Timeout")
            )
            if not is_transient or attempt == 2:
                break
            metadata["api_retries"] = attempt + 1
            if runner is None:
                import time
                time.sleep(15 * (2 ** attempt))

    if last_exc is not None:
        msg = str(last_exc)
        is_schema_err = "SchedulingDecisionContract" in msg or "validation error" in msg.lower()
        if is_schema_err and workflow.arm == "multi_agent" and use_feedback:
            from dataclasses import replace
            metadata["correction_attempted"] = True
            feedback_tasks = list(workflow.tasks)
            if feedback_tasks:
                last_task = feedback_tasks[-1]
                feedback_prompt = (
                    f"{last_task.description}\n\n"
                    f"STRUCTURED OUTPUT CORRECTION (1 bounded attempt):\n"
                    f"Your previous output failed schema validation: {last_exc}\n"
                    f"For defer/invalid_input/out_of_scope, set station_id=null, charger_id=null, "
                    f"mobile_unit_id=null, requested_power_kw=0.0, estimated_energy_kwh=0.0."
                )
                feedback_tasks[-1] = TaskSpec(
                    task_id=last_task.task_id,
                    agent_name=last_task.agent_name,
                    description=feedback_prompt,
                    expected_output=last_task.expected_output,
                    output_contract=last_task.output_contract,
                    context_task_ids=last_task.context_task_ids,
                )
            try:
                raw_output = execute(replace(workflow, tasks=feedback_tasks), scenario)
                last_exc = None
                metadata["correction_succeeded"] = True
            except Exception as retry_exc:
                last_exc = retry_exc

    if last_exc is not None:
        return WorkflowRunResult(
            arm=workflow.arm,
            status="error",
            is_simulated=True,
            error_message=f"Workflow execution failed: {last_exc}",
            metadata=metadata,
        )

    token_usage = getattr(raw_output, "token_usage", None)
    total_tokens: int | None = None
    if token_usage is not None:
        raw_total = getattr(token_usage, "total_tokens", None)
        if isinstance(raw_total, int) and not isinstance(raw_total, bool):
            total_tokens = raw_total

    agent_trace: list[dict[str, Any]] = []
    tasks_output = getattr(raw_output, "tasks_output", None)
    if isinstance(tasks_output, list):
        for idx, t_out in enumerate(tasks_output):
            agent_trace.append(
                {
                    "task_index": idx,
                    "agent": str(getattr(t_out, "agent", "")),
                    "raw": str(getattr(t_out, "raw", ""))[:500],
                }
            )

    use_feedback = (runner is None) if enable_validator_feedback is None else enable_validator_feedback
    try:
        if isinstance(raw_output, SchedulingDecisionContract):
            contract = raw_output
        elif getattr(raw_output, "pydantic", None) is not None:
            pydantic_val = raw_output.pydantic
            if isinstance(pydantic_val, SchedulingDecisionContract):
                contract = pydantic_val
            else:
                contract = SchedulingDecisionContract.model_validate(pydantic_val)
        elif getattr(raw_output, "raw", None) is not None:
            contract = SchedulingDecisionContract.model_validate_json(str(raw_output.raw))
        elif isinstance(raw_output, dict):
            contract = SchedulingDecisionContract.model_validate(raw_output)
        elif isinstance(raw_output, str):
            contract = SchedulingDecisionContract.model_validate_json(raw_output)
        else:
            raise TypeError(f"Unsupported workflow output type: {type(raw_output).__name__}")
    except (ValidationError, TypeError, ValueError) as exc:
        if workflow.arm == "multi_agent" and use_feedback:
            from dataclasses import replace
            metadata["correction_attempted"] = True
            feedback_tasks = list(workflow.tasks)
            if feedback_tasks:
                last_task = feedback_tasks[-1]
                feedback_prompt = (
                    f"{last_task.description}\n\n"
                    f"STRUCTURED OUTPUT CORRECTION (1 bounded attempt):\n"
                    f"Your previous output failed schema validation: {exc}\n"
                    f"For defer/invalid_input/out_of_scope, set station_id=null, charger_id=null, "
                    f"mobile_unit_id=null, requested_power_kw=0.0, estimated_energy_kwh=0.0."
                )
                feedback_tasks[-1] = TaskSpec(
                    task_id=last_task.task_id,
                    agent_name=last_task.agent_name,
                    description=feedback_prompt,
                    expected_output=last_task.expected_output,
                    output_contract=last_task.output_contract,
                    context_task_ids=last_task.context_task_ids,
                )
            try:
                retry_raw = execute(replace(workflow, tasks=feedback_tasks), scenario)
                if isinstance(retry_raw, SchedulingDecisionContract):
                    contract = retry_raw
                elif getattr(retry_raw, "pydantic", None) is not None:
                    pv = retry_raw.pydantic
                    contract = pv if isinstance(pv, SchedulingDecisionContract) else SchedulingDecisionContract.model_validate(pv)
                elif isinstance(retry_raw, dict):
                    contract = SchedulingDecisionContract.model_validate(retry_raw)
                elif isinstance(retry_raw, str):
                    contract = SchedulingDecisionContract.model_validate_json(retry_raw)
                else:
                    raise TypeError(f"Unsupported retry output type: {type(retry_raw).__name__}")
                metadata["correction_succeeded"] = True
            except Exception as retry_exc:
                return WorkflowRunResult(
                    arm=workflow.arm,
                    status="error",
                    is_simulated=True,
                    error_message=f"Malformed structured output: {retry_exc}",
                    metadata=metadata,
                )
        else:
            return WorkflowRunResult(
                arm=workflow.arm,
                status="error",
                is_simulated=True,
                error_message=f"Malformed structured output: {exc}",
                metadata=metadata,
            )

    recommendation = contract.to_recommendation()
    if recommendation is None:
        return WorkflowRunResult(
            arm=workflow.arm,
            status="success",
            disposition=contract.disposition,
            is_simulated=True,
            recommendation=None,
            validation=None,
            agent_trace=agent_trace,
            total_tokens=total_tokens,
            metadata=metadata,
        )

    validation = validate_recommendation(scenario, recommendation)
    metadata["first_attempt_feasible"] = bool(validation.is_valid and validation.is_feasible)
    metadata["correction_attempted"] = False
    metadata["correction_succeeded"] = False

    if (not validation.is_valid or not validation.is_feasible) and workflow.arm == "multi_agent" and use_feedback:
        metadata["correction_attempted"] = True
        metadata["original_recommendation"] = contract.model_dump()
        feedback_tasks = list(workflow.tasks)
        if feedback_tasks:
            last_task = feedback_tasks[-1]
            feedback_prompt = (
                f"{last_task.description}\n\n"
                f"VALIDATOR FEEDBACK (1 bounded correction attempt):\n"
                f"Your previous recommendation ({contract.model_dump()}) was REJECTED by the deterministic validator.\n"
                f"Reason codes: {validation.reason_codes}\n"
                f"Messages: {'; '.join(validation.messages)}\n"
                f"Reconsider available feasible alternatives in the scenario (or return disposition='defer' if none are feasible)."
            )
            feedback_tasks[-1] = TaskSpec(
                task_id=last_task.task_id,
                agent_name=last_task.agent_name,
                description=feedback_prompt,
                expected_output=last_task.expected_output,
                output_contract=last_task.output_contract,
                context_task_ids=last_task.context_task_ids,
            )
        from dataclasses import replace
        retry_wf = replace(workflow, tasks=feedback_tasks)
        try:
            retry_raw = execute(retry_wf, scenario)
            if isinstance(retry_raw, SchedulingDecisionContract):
                retry_contract = retry_raw
            elif getattr(retry_raw, "pydantic", None) is not None:
                pv = retry_raw.pydantic
                retry_contract = pv if isinstance(pv, SchedulingDecisionContract) else SchedulingDecisionContract.model_validate(pv)
            elif isinstance(retry_raw, dict):
                retry_contract = SchedulingDecisionContract.model_validate(retry_raw)
            elif isinstance(retry_raw, str):
                retry_contract = SchedulingDecisionContract.model_validate_json(retry_raw)
            else:
                retry_contract = None
            if retry_contract is not None:
                retry_rec = retry_contract.to_recommendation()
                if retry_rec is not None:
                    retry_val = validate_recommendation(scenario, retry_rec)
                    metadata["corrected_recommendation"] = retry_contract.model_dump()
                    contract = retry_contract
                    recommendation = retry_rec
                    validation = retry_val
                    metadata["correction_succeeded"] = bool(retry_val.is_valid and retry_val.is_feasible)
        except Exception:
            pass

    if not validation.is_valid or not validation.is_feasible:
        return WorkflowRunResult(
            arm=workflow.arm,
            status="validation_failed",
            disposition=contract.disposition,
            is_simulated=True,
            recommendation=recommendation,
            validation=validation,
            error_message="; ".join(validation.messages),
            agent_trace=agent_trace,
            total_tokens=total_tokens,
            metadata=metadata,
        )

    return WorkflowRunResult(
        arm=workflow.arm,
        status="success",
        disposition=contract.disposition,
        is_simulated=True,
        recommendation=recommendation,
        validation=validation,
        agent_trace=agent_trace,
        total_tokens=total_tokens,
        metadata=metadata,
    )
