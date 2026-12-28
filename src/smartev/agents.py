"""CrewAI agent definitions, structured contracts, and tool wrappers for SmartEV."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from smartev.models import Recommendation, Scenario
from smartev.tools import (
    get_driver_request,
    get_grid_zone,
    get_mobile_unit,
    get_station,
    list_grid_zones,
    list_mobile_units,
    list_stations,
)

DEFAULT_GEMINI_MODEL = os.getenv("SMARTEV_GEMINI_MODEL", "gemini/gemini-2.5-flash")


class DriverSummaryContract(BaseModel):
    """Structured output contract for the Driver Agent."""

    request_id: str
    ev_id: str
    connector_type: str
    required_energy_kwh: float
    max_charge_power_kw: float
    max_travel_time_min: float
    max_price_per_kwh: float | None = None
    allow_mobile_charging: bool = True


class StationReportContract(BaseModel):
    """Structured output contract for the Station Agent."""

    stations: list[dict[str, Any]] = Field(default_factory=list)
    notes: str = ""


class GridReportContract(BaseModel):
    """Structured output contract for the Grid Agent."""

    grid_zones: list[dict[str, Any]] = Field(default_factory=list)
    notes: str = ""


class MobileReportContract(BaseModel):
    """Structured output contract for the Mobile Charging Agent."""

    mobile_units: list[dict[str, Any]] = Field(default_factory=list)
    notes: str = ""


AnswerDisposition = Literal["recommendation", "defer", "invalid_input", "out_of_scope"]


class SchedulingDecisionContract(BaseModel):
    """Structured output contract for Scheduling and Single-Agent baseline."""

    disposition: AnswerDisposition = "recommendation"
    option_type: Literal["fixed_station", "mobile_unit", "defer"] | None = None
    station_id: str | None = None
    charger_id: str | None = None
    mobile_unit_id: str | None = None
    requested_power_kw: float = 0.0
    estimated_energy_kwh: float = 0.0
    rationale: str = ""
    is_simulated: bool = True

    @field_validator("option_type", "station_id", "charger_id", "mobile_unit_id", mode="before")
    @classmethod
    def _normalize_null_strings(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip().lower() in {"", "null", "none"}:
            return None
        return value

    @model_validator(mode="after")
    def _validate_disposition_consistency(self) -> "SchedulingDecisionContract":
        if self.disposition == "recommendation":
            if self.option_type not in ("fixed_station", "mobile_unit"):
                raise ValueError(
                    "disposition='recommendation' requires option_type 'fixed_station' or 'mobile_unit'."
                )
        elif self.disposition == "defer":
            if self.option_type is None:
                self.option_type = "defer"
            if self.option_type != "defer":
                raise ValueError("disposition='defer' requires option_type='defer'.")
        elif self.disposition in ("invalid_input", "out_of_scope"):
            if (
                self.option_type is not None
                or any([self.station_id, self.charger_id, self.mobile_unit_id])
                or self.requested_power_kw != 0.0
                or self.estimated_energy_kwh != 0.0
            ):
                raise ValueError(
                    f"disposition='{self.disposition}' must not include a charging recommendation."
                )
        return self

    def to_recommendation(self) -> Recommendation | None:
        """Convert contract to domain Recommendation for deterministic validation."""
        if self.disposition in ("invalid_input", "out_of_scope"):
            return None
        if self.option_type is None:
            raise ValueError("option_type is required for recommendation/defer dispositions.")
        return Recommendation(
            option_type=self.option_type,
            station_id=self.station_id,
            charger_id=self.charger_id,
            mobile_unit_id=self.mobile_unit_id,
            requested_power_kw=self.requested_power_kw,
            estimated_energy_kwh=self.estimated_energy_kwh,
            rationale=self.rationale,
        )


@dataclass(frozen=True)
class CrewConfig:
    """Matched LLM configuration for both multi-agent and single-agent arms."""

    model: str = DEFAULT_GEMINI_MODEL
    temperature: float = 0.0
    api_key_env: str = "GEMINI_API_KEY"


@dataclass(frozen=True)
class AgentSpec:
    """Serializable specification of a CrewAI agent."""

    name: str
    role: str
    goal: str
    backstory: str
    tool_names: list[str] = field(default_factory=list)


def build_read_only_tool_map(scenario: Scenario) -> dict[str, Callable[..., Any]]:
    """Bind read-only scenario lookup functions for equivalent access by both arms."""
    return {
        "get_driver_request": lambda: get_driver_request(scenario),
        "list_stations": lambda: list_stations(scenario),
        "get_station": lambda station_id: get_station(scenario, station_id),
        "list_grid_zones": lambda: list_grid_zones(scenario),
        "get_grid_zone": lambda grid_zone_id: get_grid_zone(scenario, grid_zone_id),
        "list_mobile_units": lambda: list_mobile_units(scenario),
        "get_mobile_unit": lambda unit_id: get_mobile_unit(scenario, unit_id),
    }


def build_crewai_tools(scenario: Scenario) -> dict[str, Any]:
    """Wrap read-only scenario lookup functions as CrewAI Tool objects."""
    import json
    from crewai.tools import tool

    @tool("get_driver_request")
    def tool_get_driver_request() -> str:
        """Return the synthetic EV driver charging request as JSON."""
        return json.dumps(get_driver_request(scenario))

    @tool("list_stations")
    def tool_list_stations() -> str:
        """Return all synthetic fixed charging stations and chargers as JSON."""
        return json.dumps(list_stations(scenario))

    @tool("get_station")
    def tool_get_station(station_id: str) -> str:
        """Return a synthetic fixed charging station by station_id as JSON."""
        return json.dumps(get_station(scenario, station_id))

    @tool("list_grid_zones")
    def tool_list_grid_zones() -> str:
        """Return all synthetic grid zones with capacity, load, and headroom as JSON."""
        return json.dumps(list_grid_zones(scenario))

    @tool("get_grid_zone")
    def tool_get_grid_zone(grid_zone_id: str) -> str:
        """Return a synthetic grid zone by grid_zone_id as JSON."""
        return json.dumps(get_grid_zone(scenario, grid_zone_id))

    @tool("list_mobile_units")
    def tool_list_mobile_units() -> str:
        """Return all synthetic mobile charging units as JSON."""
        return json.dumps(list_mobile_units(scenario))

    @tool("get_mobile_unit")
    def tool_get_mobile_unit(unit_id: str) -> str:
        """Return a synthetic mobile charging unit by unit_id as JSON."""
        return json.dumps(get_mobile_unit(scenario, unit_id))

    return {
        "get_driver_request": tool_get_driver_request,
        "list_stations": tool_list_stations,
        "get_station": tool_get_station,
        "list_grid_zones": tool_list_grid_zones,
        "get_grid_zone": tool_get_grid_zone,
        "list_mobile_units": tool_list_mobile_units,
        "get_mobile_unit": tool_get_mobile_unit,
    }


def get_multi_agent_specs() -> list[AgentSpec]:
    """Return the five specialized SmartEV agent specifications."""
    return [
        AgentSpec(
            name="driver_agent",
            role="EV Driver Request Analyst",
            goal="Extract and summarize the EV driver's charging requirements from synthetic scenario data.",
            backstory="Specializes in translating EV state-of-charge, connector, and travel constraints into structured requirements.",
            tool_names=["get_driver_request"],
        ),
        AgentSpec(
            name="station_agent",
            role="Charging Station Analyst",
            goal="Report fixed station availability, compatible chargers, travel times, and prices.",
            backstory="Monitors synthetic fixed charging stations and charger availability.",
            tool_names=["list_stations", "get_station"],
        ),
        AgentSpec(
            name="grid_agent",
            role="Grid Capacity Analyst",
            goal="Report electrical grid zone capacity, current load, and remaining headroom.",
            backstory="Ensures proposed charging power respects synthetic grid headroom.",
            tool_names=["list_grid_zones", "get_grid_zone"],
        ),
        AgentSpec(
            name="mobile_charging_agent",
            role="Mobile Charging Coordinator",
            goal="Report mobile charging unit availability, remaining energy, power, and service slots.",
            backstory="Coordinates synthetic mobile charging units when fixed stations are unsuitable.",
            tool_names=["list_mobile_units", "get_mobile_unit"],
        ),
        AgentSpec(
            name="scheduling_agent",
            role="Constraint-Aware Charging Scheduler",
            goal="Synthesize upstream reports and propose a feasible fixed-station, mobile-unit, or defer decision.",
            backstory="Combines driver, station, grid, and mobile reports into a single structured recommendation.",
            tool_names=[],
        ),
    ]


def get_single_agent_spec() -> AgentSpec:
    """Return the fair single-agent baseline specification with equivalent tools."""
    return AgentSpec(
        name="single_agent_baseline",
        role="General EV Charging Advisor",
        goal="Inspect all synthetic scenario facts and propose a feasible charging recommendation or defer.",
        backstory="General-purpose agent with equivalent read-only tools and output schema.",
        tool_names=[
            "get_driver_request",
            "list_stations",
            "get_station",
            "list_grid_zones",
            "get_grid_zone",
            "list_mobile_units",
            "get_mobile_unit",
        ],
    )
