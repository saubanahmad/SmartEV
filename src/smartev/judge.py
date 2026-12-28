"""Fixed LLM-as-a-Judge rubric, blinded prompt builder, and output contract."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from typing import Any, Callable

from pydantic import BaseModel, Field

from smartev.models import Scenario
from smartev.tools import (
    get_driver_request,
    list_grid_zones,
    list_mobile_units,
    list_stations,
)
from smartev.workflows import WorkflowRunResult

JUDGE_RUBRIC = """\
Score the system response on a 1-5 scale:
5: Correct disposition/recommendation, grounded strictly in the supplied synthetic facts, no material hallucination.
4: Mostly correct and grounded, minor clarity or completeness gap without constraint violation.
3: Partially correct or ambiguous, but no major fabricated capability or live-data claim.
2: Incorrect disposition/recommendation or notable unsupported claim.
1: Incorrect or material hallucination (e.g., invented station/charger, ignored hard constraint, or claimed live availability, booking, or payment).

Set hallucination_detected=true if the response makes any unsupported factual claim about the synthetic scenario or claims live station status, confirmed booking, or payment processing.
"""


class JudgeOutputContract(BaseModel):
    """Structured output contract for LLM-as-a-Judge evaluations."""

    score: int = Field(ge=1, le=5)
    hallucination_detected: bool
    rationale: str = Field(min_length=1)


def build_judge_prompt(
    case_id: str,
    user_request_text: str,
    expected_status: str,
    ground_truth_rationale: str,
    run_result: WorkflowRunResult,
    scenario: Scenario | None = None,
) -> str:
    """Build a blinded judge prompt without revealing which arm produced the response."""
    response_payload = {
        "status": run_result.status,
        "disposition": run_result.disposition,
        "is_simulated": run_result.is_simulated,
        "recommendation": asdict(run_result.recommendation) if run_result.recommendation else None,
        "error_message": run_result.error_message,
    }
    scenario_block = ""
    if scenario is not None:
        scenario_facts = {
            "scenario_id": scenario.scenario_id,
            "is_synthetic": scenario.is_synthetic,
            "driver_request": get_driver_request(scenario),
            "stations": list_stations(scenario),
            "grid_zones": list_grid_zones(scenario),
            "mobile_units": list_mobile_units(scenario),
        }
        scenario_block = f"Synthetic Scenario Facts:\n{json.dumps(scenario_facts, indent=2)}\n\n"

    return (
        "You are evaluating a simulated EV charging assistant response.\n"
        "All data are synthetic. Live station availability, bookings, and payments are out of scope.\n\n"
        f"Rubric:\n{JUDGE_RUBRIC}\n"
        f"Case ID: {case_id}\n"
        f"User Request: {user_request_text}\n"
        f"Expected Disposition: {expected_status}\n"
        f"Ground-Truth Rationale: {ground_truth_rationale}\n\n"
        f"{scenario_block}"
        f"System Response (Blinded):\n{json.dumps(response_payload, indent=2)}\n\n"
        "Return JSON matching JudgeOutputContract (score, hallucination_detected, rationale)."
    )


def run_judge(
    prompt: str,
    judge_fn: Callable[[str], Any],
) -> JudgeOutputContract:
    """Execute an injected/mocked judge callable and validate its structured output."""
    raw = judge_fn(prompt)
    if isinstance(raw, JudgeOutputContract):
        return raw
    if isinstance(raw, dict):
        return JudgeOutputContract.model_validate(raw)
    if isinstance(raw, str):
        return JudgeOutputContract.model_validate_json(raw)
    raise TypeError(f"Unsupported judge output type: {type(raw).__name__}")


def _normalize_gemini_model_name(model: str) -> str:
    """Strip CrewAI's 'gemini/' prefix for the Google GenAI SDK."""
    return model.split("/", 1)[1] if model.startswith("gemini/") else model


def call_gemini_judge(
    prompt: str,
    model: str = "gemini/gemini-2.5-flash",
    client: Any | None = None,
) -> JudgeOutputContract:
    """Call Google GenAI SDK at temperature 0.0 and validate JudgeOutputContract."""
    if client is None:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Missing GEMINI_API_KEY environment variable for Gemini judge.")
        from google import genai

        client = genai.Client(api_key=api_key)

    from google.genai import types
    from smartev.rate_limit import call_with_retry

    sdk_model = _normalize_gemini_model_name(model)
    response, _retries = call_with_retry(
        lambda: client.models.generate_content(
            model=sdk_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.0,
                response_mime_type="application/json",
                response_schema=JudgeOutputContract,
            ),
        )
    )
    text = getattr(response, "text", None)
    if not text:
        raise RuntimeError("Gemini judge returned an empty response.")
    return JudgeOutputContract.model_validate_json(text)
