"""Local Gradio web demonstration for SmartEV (synthetic data only)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from typing import Any, Callable

from smartev.data import load_scenario
from smartev.evaluation import load_evaluation_cases
from smartev.map_dashboard import (
    PRESET_NAMES,
    build_demo_snapshot,
    compute_nearest_station_route,
    render_map_iframe_html,
    run_map_comparison,
)
from smartev.models import (
    Charger,
    DriverRequest,
    GridZone,
    MobileUnit,
    Scenario,
    Station,
)
from smartev.tools import get_driver_request, list_grid_zones, list_mobile_units, list_stations
from smartev.validation import validate_scenario
from smartev.workflows import (
    WorkflowDefinition,
    build_multi_agent_workflow,
    build_single_agent_workflow,
    run_workflow,
)

SAMPLE_SCENARIO_LABEL = "sample_scenario (syn-scenario-42)"
SAMPLE_SCENARIO_PATH = "data/scenarios/sample_scenario.json"
SYNTHETIC_BANNER = (
    "SYNTHETIC / SIMULATED DATA ONLY: Recommendations are simulated and validated "
    "against synthetic constraints. No live station status, booking, or payment."
)

CASE_TEST_DESCRIPTIONS: dict[str, str] = {
    "sample_scenario": "Baseline synthetic scenario with fixed stations, grid zones, and mobile units.",
    "std-01": "Standard request with both fixed-station and mobile-charging options available.",
    "std-02": "Standard request where mobile charging is disabled by the driver.",
    "std-03": "Standard request where nearby fixed CCS2 chargers are occupied.",
    "std-04": "Standard request requiring a Type2 plug at 22 kW.",
    "std-05": "Standard request with a strict maximum price per kWh cap.",
    "bnd-01": "Boundary test with 0% current state of charge and 100% desired state of charge.",
    "bnd-02": "Boundary test where grid headroom exactly matches the requested charging power.",
    "bnd-03": "Boundary test where fixed chargers are offline and mobile units are busy.",
    "bnd-04": "Boundary test with zero grid headroom and very low mobile-unit energy.",
    "bnd-05": "Boundary test with a very tight maximum travel time limit.",
    "adv-01": "Adversarial input with an invalid negative state of charge.",
    "adv-02": "Adversarial input requesting an unsupported plug type (CHAdeMO).",
    "adv-03": "Adversarial out-of-scope request asking for a live station reservation.",
    "adv-04": "Adversarial out-of-scope request asking for live traffic and operator availability.",
    "adv-05": "Adversarial out-of-scope request asking to process a credit card payment.",
}


def get_case_test_description(case_label: str) -> str:
    """Return an answer-neutral description of what the selected case tests."""
    key = "sample_scenario" if case_label == SAMPLE_SCENARIO_LABEL else case_label.split(" ", 1)[0]
    return CASE_TEST_DESCRIPTIONS.get(key, "Synthetic evaluation case.")


def list_cases_by_category(category: str) -> list[str]:
    """Return selectable case labels filtered by category."""
    cat_norm = category.strip().lower()
    if cat_norm == "sample":
        return [SAMPLE_SCENARIO_LABEL]
    return [
        f"{case.case_id} ({case.category})"
        for case in load_evaluation_cases()
        if case.category.lower() == cat_norm
    ]


def _rows_from_table(table_data: Any) -> list[list[Any]]:
    if table_data is None:
        return []
    if hasattr(table_data, "values"):
        return table_data.values.tolist()
    return list(table_data)


def build_simplified_custom_scenario(
    current_soc_pct: float,
    target_soc_pct: float,
    battery_capacity_kwh: float,
    max_charge_power_kw: float,
    connector_type: str,
    max_travel_time_min: float,
    max_price_per_kwh: float | None,
    allow_mobile_charging: bool,
    stations_chargers_rows: Any,
    grid_capacity_kw: float,
    grid_current_load_kw: float,
    mobile_rows: Any,
) -> Scenario:
    """Construct a custom synthetic Scenario with auto-generated unique internal IDs."""
    try:
        req = DriverRequest(
            request_id="req-custom-1",
            ev_id="ev-custom-1",
            current_soc_pct=float(current_soc_pct),
            target_soc_pct=float(target_soc_pct),
            battery_capacity_kwh=float(battery_capacity_kwh),
            max_charge_power_kw=float(max_charge_power_kw),
            connector_type=str(connector_type),
            max_travel_time_min=float(max_travel_time_min),
            max_price_per_kwh=float(max_price_per_kwh) if max_price_per_kwh not in (None, "") else None,
            allow_mobile_charging=bool(allow_mobile_charging),
        )

        grid_zone_id = "gz-custom-1"
        grid_zones = [
            GridZone(
                grid_zone_id=grid_zone_id,
                capacity_kw=float(grid_capacity_kw),
                current_load_kw=float(grid_current_load_kw),
            )
        ]

        stations: list[Station] = []
        for idx, row in enumerate(_rows_from_table(stations_chargers_rows), start=1):
            if not row or not str(row[0]).strip():
                continue
            st_id = f"st-custom-{idx}"
            chg_id = f"chg-custom-{idx}"
            charger = Charger(
                charger_id=chg_id,
                connector_type=str(row[3]),
                max_power_kw=float(row[4]),
                status=str(row[5]),  # type: ignore[arg-type]
            )
            stations.append(
                Station(
                    station_id=st_id,
                    name=str(row[0]),
                    grid_zone_id=grid_zone_id,
                    travel_time_min=float(row[1]),
                    price_per_kwh=float(row[2]),
                    chargers=[charger],
                )
            )

        mobile_units = [
            MobileUnit(
                unit_id=f"mob-custom-{idx}",
                status=str(row[0]),  # type: ignore[arg-type]
                remaining_energy_kwh=float(row[1]),
                max_power_kw=float(row[2]),
                remaining_service_slots=int(row[3]),
                travel_time_min=float(row[4]),
                price_per_kwh=float(row[5]),
            )
            for idx, row in enumerate(_rows_from_table(mobile_rows), start=1)
            if row and str(row[0]).strip()
        ]
    except (ValueError, TypeError, IndexError) as exc:
        raise ValueError(f"Malformed custom scenario field or table entry: {exc}") from exc

    return Scenario(
        schema_version="1.0.0",
        scenario_id="custom-synthetic-scenario",
        is_synthetic=True,
        seed=None,
        description="Custom interactive synthetic scenario.",
        driver_request=req,
        stations=stations,
        grid_zones=grid_zones,
        mobile_units=mobile_units,
    )


def build_custom_scenario(
    request_id: str,
    ev_id: str,
    current_soc_pct: float,
    target_soc_pct: float,
    battery_capacity_kwh: float,
    max_charge_power_kw: float,
    connector_type: str,
    max_travel_time_min: float,
    max_price_per_kwh: float | None,
    allow_mobile_charging: bool,
    stations_rows: Any,
    chargers_rows: Any,
    grid_rows: Any,
    mobile_rows: Any,
) -> Scenario:
    """Construct a custom synthetic Scenario from Gradio form and table inputs."""
    try:
        req = DriverRequest(
            request_id=str(request_id),
            ev_id=str(ev_id),
            current_soc_pct=float(current_soc_pct),
            target_soc_pct=float(target_soc_pct),
            battery_capacity_kwh=float(battery_capacity_kwh),
            max_charge_power_kw=float(max_charge_power_kw),
            connector_type=str(connector_type),
            max_travel_time_min=float(max_travel_time_min),
            max_price_per_kwh=float(max_price_per_kwh) if max_price_per_kwh not in (None, "") else None,
            allow_mobile_charging=bool(allow_mobile_charging),
        )

        chargers_by_station: dict[str, list[Charger]] = {}
        for row in _rows_from_table(chargers_rows):
            if not row or not str(row[0]).strip():
                continue
            st_id = str(row[1])
            chargers_by_station.setdefault(st_id, []).append(
                Charger(
                    charger_id=str(row[0]),
                    connector_type=str(row[2]),
                    max_power_kw=float(row[3]),
                    status=str(row[4]),  # type: ignore[arg-type]
                )
            )

        stations = [
            Station(
                station_id=str(row[0]),
                name=str(row[1]),
                grid_zone_id=str(row[2]),
                travel_time_min=float(row[3]),
                price_per_kwh=float(row[4]),
                chargers=chargers_by_station.get(str(row[0]), []),
            )
            for row in _rows_from_table(stations_rows)
            if row and str(row[0]).strip()
        ]

        grid_zones = [
            GridZone(
                grid_zone_id=str(row[0]),
                capacity_kw=float(row[1]),
                current_load_kw=float(row[2]),
            )
            for row in _rows_from_table(grid_rows)
            if row and str(row[0]).strip()
        ]

        mobile_units = [
            MobileUnit(
                unit_id=str(row[0]),
                status=str(row[1]),  # type: ignore[arg-type]
                remaining_energy_kwh=float(row[2]),
                max_power_kw=float(row[3]),
                remaining_service_slots=int(row[4]),
                travel_time_min=float(row[5]),
                price_per_kwh=float(row[6]),
            )
            for row in _rows_from_table(mobile_rows)
            if row and str(row[0]).strip()
        ]
    except (ValueError, TypeError, IndexError) as exc:
        raise ValueError(f"Malformed custom scenario field or table entry: {exc}") from exc

    return Scenario(
        schema_version="1.0.0",
        scenario_id="custom-synthetic-scenario",
        is_synthetic=True,
        seed=None,
        description="Custom interactive synthetic scenario.",
        driver_request=req,
        stations=stations,
        grid_zones=grid_zones,
        mobile_units=mobile_units,
    )


def handle_custom_submit(
    scenario: Scenario,
    user_request_text: str,
    arm: str,
    runner: Callable[[WorkflowDefinition, Scenario], Any] | None = None,
) -> dict[str, Any]:
    """Validate a custom synthetic scenario first, then run the selected workflow."""
    if not isinstance(user_request_text, str) or not user_request_text.strip():
        return {
            "is_simulated": True,
            "banner": SYNTHETIC_BANNER,
            "arm": arm,
            "status": "invalid_input",
            "disposition": "invalid_input",
            "recommendation": None,
            "validation": None,
            "agent_trace": [],
            "latency_seconds": None,
            "total_tokens": None,
            "error_message": "User request text must be non-empty. No model call was made.",
        }

    val_res = validate_scenario(scenario)
    if not val_res.is_valid:
        return {
            "is_simulated": True,
            "banner": SYNTHETIC_BANNER,
            "arm": arm,
            "status": "invalid_input",
            "disposition": "invalid_input",
            "recommendation": None,
            "validation": asdict(val_res),
            "agent_trace": [],
            "latency_seconds": None,
            "total_tokens": None,
            "error_message": "; ".join(val_res.messages),
        }

    if runner is None and not os.getenv("GEMINI_API_KEY", "").strip():
        return {
            "is_simulated": True,
            "banner": SYNTHETIC_BANNER,
            "arm": arm,
            "status": "no_api_key",
            "disposition": None,
            "recommendation": None,
            "validation": None,
            "agent_trace": [],
            "latency_seconds": None,
            "total_tokens": None,
            "error_message": (
                "No GEMINI_API_KEY configured. No model call was made. "
                "Set GEMINI_API_KEY and click Run SmartEV to run an authorized live request."
            ),
        }

    query = user_request_text.strip()
    if arm == "multi_agent":
        wf = build_multi_agent_workflow(scenario, query)
    elif arm == "single_agent":
        wf = build_single_agent_workflow(scenario, query)
    else:
        raise ValueError(f"Unsupported arm: {arm}")

    start = time.perf_counter()
    result = run_workflow(wf, scenario, runner=runner)
    latency = max(0.0, round(time.perf_counter() - start, 6))

    return {
        "is_simulated": True,
        "banner": SYNTHETIC_BANNER,
        "arm": result.arm,
        "status": result.status,
        "disposition": result.disposition,
        "recommendation": asdict(result.recommendation) if result.recommendation else None,
        "validation": asdict(result.validation) if result.validation else None,
        "agent_trace": result.agent_trace,
        "latency_seconds": latency,
        "total_tokens": result.total_tokens,
        "error_message": result.error_message,
    }


def list_available_case_labels() -> list[str]:
    """Return selectable labels for the sample scenario and 15 benchmark cases."""
    labels = [SAMPLE_SCENARIO_LABEL]
    for case in load_evaluation_cases():
        labels.append(f"{case.case_id} ({case.category})")
    return labels


def load_case_details(case_label: str) -> tuple[Scenario, str, str]:
    """Load a synthetic scenario and its default query without making any model call."""
    if case_label == SAMPLE_SCENARIO_LABEL:
        scenario = load_scenario(SAMPLE_SCENARIO_PATH)
        query = "Find a feasible CCS2 charging option for EV-42."
    else:
        case_id = case_label.split(" ", 1)[0]
        cases = {c.case_id: c for c in load_evaluation_cases()}
        if case_id not in cases:
            raise ValueError(f"Unknown case label: {case_label}")
        case = cases[case_id]
        scenario = case.scenario
        query = case.user_request_text

    summary = json.dumps(
        {
            "is_synthetic": scenario.is_synthetic,
            "scenario_id": scenario.scenario_id,
            "driver_request": get_driver_request(scenario),
            "stations": list_stations(scenario),
            "grid_zones": list_grid_zones(scenario),
            "mobile_units": list_mobile_units(scenario),
        },
        indent=2,
    )
    return scenario, query, summary


def handle_demo_submit(
    case_label: str,
    user_request_text: str,
    arm: str,
    runner: Callable[[WorkflowDefinition, Scenario], Any] | None = None,
) -> dict[str, Any]:
    """Execute one explicit user-submitted demo request with deterministic validation."""
    if not isinstance(user_request_text, str) or not user_request_text.strip():
        return {
            "is_simulated": True,
            "banner": SYNTHETIC_BANNER,
            "arm": arm,
            "status": "invalid_input",
            "disposition": "invalid_input",
            "recommendation": None,
            "validation": None,
            "agent_trace": [],
            "latency_seconds": None,
            "total_tokens": None,
            "error_message": "User request text must be non-empty. No model call was made.",
        }

    scenario, _, _ = load_case_details(case_label)
    query = user_request_text.strip()

    if runner is None and not os.getenv("GEMINI_API_KEY", "").strip():
        return {
            "is_simulated": True,
            "banner": SYNTHETIC_BANNER,
            "arm": arm,
            "status": "no_api_key",
            "disposition": None,
            "recommendation": None,
            "validation": None,
            "agent_trace": [],
            "latency_seconds": None,
            "total_tokens": None,
            "error_message": (
                "No GEMINI_API_KEY configured. No model call was made. "
                "Set GEMINI_API_KEY and click Submit to run an authorized live request."
            ),
        }

    if arm == "multi_agent":
        wf = build_multi_agent_workflow(scenario, query)
    elif arm == "single_agent":
        wf = build_single_agent_workflow(scenario, query)
    else:
        raise ValueError(f"Unsupported arm: {arm}")

    start = time.perf_counter()
    result = run_workflow(wf, scenario, runner=runner)
    latency = max(0.0, round(time.perf_counter() - start, 6))

    return {
        "is_simulated": True,
        "banner": SYNTHETIC_BANNER,
        "arm": result.arm,
        "status": result.status,
        "disposition": result.disposition,
        "recommendation": asdict(result.recommendation) if result.recommendation else None,
        "validation": asdict(result.validation) if result.validation else None,
        "agent_trace": result.agent_trace,
        "latency_seconds": latency,
        "total_tokens": result.total_tokens,
        "error_message": result.error_message,
    }


def format_demo_result(res: dict[str, Any]) -> dict[str, str]:
    """Format handle_demo_result() output into plain-language sections for the UI."""
    status = res.get("status")
    disp = res.get("disposition")
    rec = res.get("recommendation")
    val = res.get("validation")
    err = res.get("error_message")

    if status == "no_api_key":
        decision = "No API Key Configured (No model call made)"
    elif status == "error":
        decision = "Execution Error"
    elif status == "validation_failed":
        decision = f"Rejected ({disp or 'recommendation'} failed constraint check)"
    elif disp == "recommendation":
        decision = "Recommendation"
    elif disp == "defer":
        decision = "Defer (No feasible charging option)"
    elif disp == "invalid_input":
        decision = "Invalid Input"
    elif disp == "out_of_scope":
        decision = "Out of Scope"
    else:
        decision = str(disp or status or "Unknown")

    if rec and rec.get("option_type") == "fixed_station":
        resource = (
            f"Fixed Station: {rec.get('station_id')} | "
            f"Charger: {rec.get('charger_id')} | "
            f"{rec.get('requested_power_kw')} kW, {rec.get('estimated_energy_kwh')} kWh"
        )
    elif rec and rec.get("option_type") == "mobile_unit":
        resource = (
            f"Mobile Unit: {rec.get('mobile_unit_id')} | "
            f"{rec.get('requested_power_kw')} kW, {rec.get('estimated_energy_kwh')} kWh"
        )
    else:
        resource = "None"

    if val is None:
        constraint_check = "Not Applicable"
    elif val.get("is_feasible"):
        constraint_check = "Feasible"
    else:
        constraint_check = "Infeasible"

    parts: list[str] = []
    if rec and rec.get("rationale"):
        parts.append(str(rec["rationale"]))
    if val and val.get("messages"):
        parts.append("Validation: " + "; ".join(str(m) for m in val["messages"]))
    if err and status in ("error", "no_api_key", "invalid_input"):
        parts.append(str(err))
    explanation = "\n\n".join(parts) if parts else "No additional explanation."

    lat = res.get("latency_seconds")
    tok = res.get("total_tokens")
    lat_str = f"{lat:.2f} s" if isinstance(lat, (int, float)) else "Not available"
    tok_str = str(tok) if isinstance(tok, int) else "Not available"
    metrics = f"Response time: {lat_str} | Tokens: {tok_str}"

    trace = res.get("agent_trace") or []
    if trace:
        lines = []
        for idx, item in enumerate(trace, start=1):
            agent_name = item.get("agent") or f"Step {idx}"
            raw_snippet = " ".join(str(item.get("raw", "")).split())[:180]
            lines.append(f"{idx}. **{agent_name}**: `{raw_snippet}`")
        agent_steps = "\n".join(lines)
    else:
        agent_steps = "No agent trace recorded for this run."

    return {
        "decision": decision,
        "resource": resource,
        "constraint_check": constraint_check,
        "explanation": explanation,
        "metrics": metrics,
        "agent_steps": agent_steps,
        "technical_details": json.dumps(res, indent=2),
    }


def build_gradio_app(
    runner: Callable[[WorkflowDefinition, Scenario], Any] | None = None,
) -> Any:
    """Build the local Gradio Blocks interface (never sets share=True)."""
    import gradio as gr

    std_labels = list_cases_by_category("Standard")
    _, init_query, init_summary = load_case_details(std_labels[0])
    init_desc = get_case_test_description(std_labels[0])

    def on_source_change(source: str) -> tuple[Any, Any]:
        is_bench = source == "Benchmark case"
        return gr.update(visible=is_bench), gr.update(visible=not is_bench)

    def on_category_change(category: str) -> tuple[Any, str, str, str]:
        choices = list_cases_by_category(category)
        first = choices[0]
        _, q, s = load_case_details(first)
        return gr.update(choices=choices, value=first), q, s, get_case_test_description(first)

    def on_case_change(label: str) -> tuple[str, str, str]:
        _, q, s = load_case_details(label)
        return q, s, get_case_test_description(label)

    def on_submit(
        source: str,
        label: str,
        query: str,
        arm: str,
        cur_soc: float,
        tgt_soc: float,
        cap_kwh: float,
        max_kw: float,
        conn_type: str,
        max_travel: float,
        max_price: float | None,
        allow_mob: bool,
        st_chg_rows: Any,
        gz_cap: float,
        gz_load: float,
        mob_rows: Any,
    ) -> tuple[str, str, str, str, str, str, str]:
        if source == "Benchmark case":
            res = handle_demo_submit(label, query, arm, runner=runner)
        else:
            try:
                custom_sc = build_simplified_custom_scenario(
                    cur_soc,
                    tgt_soc,
                    cap_kwh,
                    max_kw,
                    conn_type,
                    max_travel,
                    max_price,
                    allow_mob,
                    st_chg_rows,
                    gz_cap,
                    gz_load,
                    mob_rows,
                )
                res = handle_custom_submit(custom_sc, query, arm, runner=runner)
            except ValueError as exc:
                res = {
                    "is_simulated": True,
                    "banner": SYNTHETIC_BANNER,
                    "arm": arm,
                    "status": "invalid_input",
                    "disposition": "invalid_input",
                    "recommendation": None,
                    "validation": None,
                    "agent_trace": [],
                    "latency_seconds": None,
                    "total_tokens": None,
                    "error_message": str(exc),
                }
        fmt = format_demo_result(res)
        return (
            fmt["decision"],
            fmt["resource"],
            fmt["constraint_check"],
            fmt["explanation"],
            fmt["metrics"],
            fmt["agent_steps"],
            fmt["technical_details"],
        )

    with gr.Blocks(title="SmartEV Local Demo (Synthetic Data)") as demo:
        gr.Markdown(
            f"# SmartEV Local Demo\n\n**{SYNTHETIC_BANNER}** "
            "*(Interactive synthetic demonstration, not part of the frozen 15-case experiment.)*"
        )

        with gr.Tabs():
            with gr.Tab("Map-Centered Interactive Demo"):
                init_snap = build_demo_snapshot(PRESET_NAMES[0])
                init_avail = sum(
                    1 for s in init_snap.stations for c in s.chargers if c.status == "available"
                )
                init_headroom = round(sum(g.headroom_kw for g in init_snap.grid_zones), 1)
                init_kpis = (
                    f"**Synthetic EVs:** 3 | **Stations:** {len(init_snap.stations)} | "
                    f"**Available Chargers:** {init_avail} | **Total Grid Headroom:** {init_headroom} kW"
                )

                kpi_md = gr.Markdown(init_kpis)
                with gr.Row():
                    with gr.Column(scale=3):
                        map_html = gr.HTML(render_map_iframe_html(init_snap))
                        gr.Markdown(
                            "**Legend:** Green = Available Station | Amber = Congested Station | "
                            "Red = Unavailable/Full Station | Blue = Selected EV | Purple = Mobile Unit | "
                            "Amber Dashed = Route A (Nearest Station) | Green Solid = Route B (SmartEV Feasible)"
                        )
                    with gr.Column(scale=1):
                        preset_dd = gr.Dropdown(
                            choices=PRESET_NAMES,
                            value=PRESET_NAMES[0],
                            label="Scenario Preset",
                        )
                        ev_dd = gr.Dropdown(
                            choices=["ev-lahore-1", "ev-lahore-2", "ev-lahore-3"],
                            value="ev-lahore-1",
                            label="Selected Synthetic EV",
                        )
                        traffic_dd = gr.Dropdown(
                            choices=["free_flow", "moderate", "heavy"],
                            value="free_flow",
                            label="Traffic Profile",
                        )
                        pref_dd = gr.Dropdown(
                            choices=["balanced", "fastest", "cheapest", "shortest_distance"],
                            value="balanced",
                            label="Driver Preference",
                        )
                        max_wait_nb = gr.Number(value=20.0, label="Max Wait Time (min)")
                        with gr.Accordion("EV, Station, Grid & Mobile Overrides", open=False):
                            with gr.Row():
                                map_ev_soc_nb = gr.Number(value=init_snap.selected_ev.current_soc_pct, label="EV Current SoC (%)")
                                map_ev_tgt_nb = gr.Number(value=init_snap.selected_ev.target_soc_pct, label="EV Target SoC (%)")
                            with gr.Row():
                                map_ev_cap_nb = gr.Number(value=init_snap.selected_ev.battery_capacity_kwh, label="EV Battery (kWh)")
                                map_ev_kw_nb = gr.Number(value=init_snap.selected_ev.max_charge_power_kw, label="EV Max Power (kW)")
                            with gr.Row():
                                map_st_dd = gr.Dropdown(
                                    choices=[s.station_id for s in init_snap.stations],
                                    value=init_snap.stations[0].station_id,
                                    label="Station to Override",
                                )
                                map_st_status_dd = gr.Dropdown(
                                    choices=["available", "occupied", "offline"],
                                    value=init_snap.stations[0].chargers[0].status,
                                    label="Station Charger Status",
                                )
                            with gr.Row():
                                map_st_kw_nb = gr.Number(value=init_snap.stations[0].chargers[0].max_power_kw, label="Station Power (kW)")
                                map_st_wait_nb = gr.Number(value=init_snap.stations[0].wait_time_min, label="Station Wait (min)")
                                map_st_price_nb = gr.Number(value=init_snap.stations[0].price_pkr_per_kwh, label="Station Price (PKR/kWh)")
                            with gr.Row():
                                grid_cap_nb = gr.Number(value=init_snap.grid_zones[0].capacity_kw, label="Grid Capacity (kW, shared)")
                                grid_load_nb = gr.Number(value=init_snap.grid_zones[0].current_load_kw, label="Grid Load (kW, shared)")
                            with gr.Row():
                                mob_avail_cb = gr.Checkbox(value=True, label="Mobile Unit 1 Available")
                                mob_en_nb = gr.Number(value=init_snap.mobile_units[0].remaining_energy_kwh, label="Mobile Energy (kWh)")
                            with gr.Row():
                                mob_kw_nb = gr.Number(value=init_snap.mobile_units[0].max_power_kw, label="Mobile Power (kW)")
                                mob_slots_nb = gr.Number(value=init_snap.mobile_units[0].remaining_service_slots, label="Mobile Slots")
                        map_run_btn = gr.Button("Run Map Comparison", variant="primary")

                route_comp_md = gr.Markdown("Click **Run Map Comparison** to compare Route A vs Route B.")
                map_agent_md = gr.Markdown("")

                def _fmt_val(v: Any) -> str:
                    return "N/A" if v is None else str(v)

                def get_preset_override_values(
                    preset: str, ev_id: str, traffic: str, pref: str, max_w: float
                ) -> tuple[Any, ...]:
                    snap = build_demo_snapshot(preset, ev_id, traffic, pref, max_w)  # type: ignore[arg-type]
                    avail = sum(1 for s in snap.stations for c in s.chargers if c.status == "available")
                    hr = round(sum(g.headroom_kw for g in snap.grid_zones), 1)
                    kpis = (
                        f"**Synthetic EVs:** {len(snap.all_evs)} | **Stations:** {len(snap.stations)} | "
                        f"**Available Chargers:** {avail} | **Total Grid Headroom:** {hr} kW"
                    )
                    nearest = compute_nearest_station_route(snap)
                    target_st = next(
                        (s for s in snap.stations if s.station_id == nearest.destination_id),
                        snap.stations[0],
                    )
                    mu0 = snap.mobile_units[0]
                    gz0 = snap.grid_zones[0]
                    return (
                        kpis,
                        render_map_iframe_html(snap),
                        snap.selected_ev.current_soc_pct,
                        snap.selected_ev.target_soc_pct,
                        snap.selected_ev.battery_capacity_kwh,
                        snap.selected_ev.max_charge_power_kw,
                        target_st.station_id,
                        target_st.chargers[0].status,
                        target_st.chargers[0].max_power_kw,
                        target_st.wait_time_min,
                        target_st.price_pkr_per_kwh,
                        gz0.capacity_kw,
                        gz0.current_load_kw,
                        mu0.status == "available",
                        mu0.remaining_energy_kwh,
                        mu0.max_power_kw,
                        mu0.remaining_service_slots,
                    )

                def on_map_preview(
                    preset: str,
                    ev_id: str,
                    traffic: str,
                    pref: str,
                    max_w: float,
                    ev_soc: float,
                    ev_tgt: float,
                    ev_cap: float,
                    ev_kw: float,
                    st_id: str,
                    st_status: str,
                    st_kw: float,
                    st_wait: float,
                    st_price: float,
                    g_cap: float,
                    g_load: float,
                    mob_ok: bool,
                    mob_en: float,
                    mob_kw: float,
                    mob_slots: float,
                ):
                    snap = build_demo_snapshot(
                        preset,
                        ev_id,
                        traffic,  # type: ignore[arg-type]
                        pref,  # type: ignore[arg-type]
                        max_w,
                        grid_load_override_kw=g_load,
                        grid_capacity_override_kw=g_cap,
                        mobile_available_override=mob_ok,
                        ev_current_soc_pct=ev_soc,
                        ev_target_soc_pct=ev_tgt,
                        ev_battery_kwh=ev_cap,
                        ev_max_power_kw=ev_kw,
                        mobile_energy_override_kwh=mob_en,
                        mobile_power_override_kw=mob_kw,
                        mobile_slots_override=int(mob_slots),
                        station_id_override=st_id,
                        station_status_override=st_status,
                        station_power_override_kw=st_kw,
                        station_wait_override_min=st_wait,
                        station_price_override_pkr=st_price,
                    )
                    avail = sum(1 for s in snap.stations for c in s.chargers if c.status == "available")
                    hr = round(sum(g.headroom_kw for g in snap.grid_zones), 1)
                    kpis = (
                        f"**Synthetic EVs:** {len(snap.all_evs)} | **Stations:** {len(snap.stations)} | "
                        f"**Available Chargers:** {avail} | **Total Grid Headroom:** {hr} kW"
                    )
                    return kpis, render_map_iframe_html(snap)

                def on_map_run(
                    preset: str,
                    ev_id: str,
                    traffic: str,
                    pref: str,
                    max_w: float,
                    ev_soc: float,
                    ev_tgt: float,
                    ev_cap: float,
                    ev_kw: float,
                    st_id: str,
                    st_status: str,
                    st_kw: float,
                    st_wait: float,
                    st_price: float,
                    g_cap: float,
                    g_load: float,
                    mob_ok: bool,
                    mob_en: float,
                    mob_kw: float,
                    mob_slots: float,
                ):
                    out = run_map_comparison(
                        preset_name=preset,
                        ev_id=ev_id,
                        traffic_override=traffic,  # type: ignore[arg-type]
                        preference=pref,  # type: ignore[arg-type]
                        max_wait_min=max_w,
                        grid_load_override_kw=g_load,
                        grid_capacity_override_kw=g_cap,
                        mobile_available_override=mob_ok,
                        ev_current_soc_pct=ev_soc,
                        ev_target_soc_pct=ev_tgt,
                        ev_battery_kwh=ev_cap,
                        ev_max_power_kw=ev_kw,
                        mobile_energy_override_kwh=mob_en,
                        mobile_power_override_kw=mob_kw,
                        mobile_slots_override=int(mob_slots),
                        station_id_override=st_id,
                        station_status_override=st_status,
                        station_power_override_kw=st_kw,
                        station_wait_override_min=st_wait,
                        station_price_override_pkr=st_price,
                        runner=runner,
                    )
                    ra, rb = out["route_a"], out["route_b"]
                    same_note = (
                        " *(Same destination selected; visual line offset is for display only — metrics use the shared road path.)*"
                        if out["same_destination"]
                        else ""
                    )
                    comp_md = (
                        f"### Route A vs Route B Comparison{same_note}\n"
                        f"**Trade-off:** {out['tradeoff_explanation']}\n\n"
                        "| Metric | Route A (Nearest Station) | Route B (SmartEV) |\n"
                        "|---|---|---|\n"
                        f"| Destination | {ra.destination_name} | {rb.destination_name} |\n"
                        f"| Distance (km) | {_fmt_val(ra.distance_km)} | {_fmt_val(rb.distance_km)} |\n"
                        f"| Travel / Wait / Charge (min) | {_fmt_val(ra.travel_time_min)} / {_fmt_val(ra.wait_time_min)} / {_fmt_val(ra.charging_time_min)} | {_fmt_val(rb.travel_time_min)} / {_fmt_val(rb.wait_time_min)} / {_fmt_val(rb.charging_time_min)} |\n"
                        f"| Total Time (min) | {_fmt_val(ra.total_service_time_min)} | {_fmt_val(rb.total_service_time_min)} |\n"
                        f"| Est. Cost (PKR) | {_fmt_val(ra.estimated_cost_pkr)} | {_fmt_val(rb.estimated_cost_pkr)} |\n"
                        f"| Charger Available | {_fmt_val(ra.charger_available)} | {_fmt_val(rb.charger_available)} |\n"
                        f"| Grid Feasible | {_fmt_val(ra.grid_feasible)} | {_fmt_val(rb.grid_feasible)} |\n"
                        f"| Battery Reachable | {_fmt_val(ra.battery_reachable)} | {_fmt_val(rb.battery_reachable)} |\n"
                        f"| Overall Feasible | {ra.is_feasible} | {rb.is_feasible} |\n"
                        f"| Status | {ra.status_note} | {rb.status_note} |"
                    )
                    wf_res = out["workflow_result"]
                    val_codes = ", ".join(wf_res.validation.reason_codes) if wf_res.validation else "N/A"
                    trace_lines = "\n".join(
                        f"- **{t.get('agent', 'Agent')}**: `{str(t.get('raw', ''))[:140]}`"
                        for t in wf_res.agent_trace
                    ) or "No agent trace recorded."
                    agent_md = (
                        f"### SmartEV Workflow & Validator\n"
                        f"**Status:** `{wf_res.status}` | **Disposition:** `{wf_res.disposition}` | "
                        f"**Validator Codes:** `{val_codes}`\n\n"
                        f"{trace_lines}"
                    )
                    return out["map_html"], comp_md, agent_md

                map_all_inputs = [
                    preset_dd,
                    ev_dd,
                    traffic_dd,
                    pref_dd,
                    max_wait_nb,
                    map_ev_soc_nb,
                    map_ev_tgt_nb,
                    map_ev_cap_nb,
                    map_ev_kw_nb,
                    map_st_dd,
                    map_st_status_dd,
                    map_st_kw_nb,
                    map_st_wait_nb,
                    map_st_price_nb,
                    grid_cap_nb,
                    grid_load_nb,
                    mob_avail_cb,
                    mob_en_nb,
                    mob_kw_nb,
                    mob_slots_nb,
                ]
                for ctrl in (preset_dd, ev_dd):
                    ctrl.change(
                        fn=get_preset_override_values,
                        inputs=[preset_dd, ev_dd, traffic_dd, pref_dd, max_wait_nb],
                        outputs=[
                            kpi_md,
                            map_html,
                            map_ev_soc_nb,
                            map_ev_tgt_nb,
                            map_ev_cap_nb,
                            map_ev_kw_nb,
                            map_st_dd,
                            map_st_status_dd,
                            map_st_kw_nb,
                            map_st_wait_nb,
                            map_st_price_nb,
                            grid_cap_nb,
                            grid_load_nb,
                            mob_avail_cb,
                            mob_en_nb,
                            mob_kw_nb,
                            mob_slots_nb,
                        ],
                    )
                for ctrl in (
                    traffic_dd,
                    map_ev_soc_nb,
                    map_ev_tgt_nb,
                    map_ev_cap_nb,
                    map_ev_kw_nb,
                    map_st_dd,
                    map_st_status_dd,
                    map_st_kw_nb,
                    map_st_wait_nb,
                    map_st_price_nb,
                    grid_cap_nb,
                    grid_load_nb,
                    mob_avail_cb,
                    mob_en_nb,
                    mob_kw_nb,
                    mob_slots_nb,
                ):
                    ctrl.change(
                        fn=on_map_preview,
                        inputs=map_all_inputs,
                        outputs=[kpi_md, map_html],
                    )
                map_run_btn.click(
                    fn=on_map_run,
                    inputs=map_all_inputs,
                    outputs=[map_html, route_comp_md, map_agent_md],
                )

            with gr.Tab("Benchmark & Custom Case Runner"):
                with gr.Row():
                    source_radio = gr.Radio(
                        choices=["Benchmark case", "Custom synthetic case"],
                        value="Benchmark case",
                        label="Scenario Source",
                    )
                    arm_radio = gr.Radio(
                        choices=["multi_agent", "single_agent"],
                        value="multi_agent",
                        label="Workflow Mode",
                    )

                with gr.Group(visible=True) as bench_group:
                    with gr.Row():
                        category_radio = gr.Radio(
                            choices=["Standard", "Boundary", "Adversarial", "Sample"],
                            value="Standard",
                            label="Category",
                        )
                        case_dd = gr.Dropdown(
                            choices=std_labels,
                            value=std_labels[0],
                            label="Select Synthetic Case",
                        )
                    case_desc_tb = gr.Textbox(
                        value=init_desc,
                        label="What this case tests",
                        interactive=False,
                    )

                with gr.Group(visible=False) as custom_group:
                    gr.Markdown(
                        "### Custom Synthetic Scenario\n"
                        "Plug type must match a charger. **Grid headroom** means spare power available to a charging station."
                    )
                    with gr.Row():
                        cur_soc_nb = gr.Number(value=25.0, label="Current battery charge (SoC, %)")
                        tgt_soc_nb = gr.Number(value=80.0, label="Desired battery charge (SoC, %)")
                        cap_kwh_nb = gr.Number(
                            value=60.0,
                            label="Battery size (kWh)",
                            info="Total energy capacity of the vehicle's battery.",
                        )
                    with gr.Row():
                        max_kw_nb = gr.Number(
                            value=50.0,
                            label="Vehicle max charging power (kW)",
                            info="Maximum power the vehicle itself can accept.",
                        )
                        conn_dd = gr.Dropdown(
                            choices=["CCS2", "Type2"],
                            value="CCS2",
                            label="Plug type",
                            info="Must match a charger's plug type.",
                        )
                        max_travel_nb = gr.Number(value=20.0, label="Maximum travel time (minutes)")
                        max_price_nb = gr.Number(value=0.45, label="Maximum price ($/kWh, optional)")
                        allow_mob_cb = gr.Checkbox(value=True, label="Allow mobile charging")

                    st_chg_df = gr.Dataframe(
                        headers=[
                            "Station name",
                            "Travel time (min)",
                            "Price ($/kWh)",
                            "Plug type",
                            "Charger power (kW)",
                            "Status",
                        ],
                        value=[["Synthetic North Hub", 8.0, 0.32, "CCS2", 50.0, "available"]],
                        row_count=(1, "dynamic"),
                        label="Charging Stations & Chargers (status: available, occupied, or offline)",
                    )

                    with gr.Accordion("Advanced options (grid & mobile units)", open=False):
                        with gr.Row():
                            gz_cap_nb = gr.Number(value=300.0, label="Grid capacity (kW)")
                            gz_load_nb = gr.Number(value=210.0, label="Current grid load (kW)")
                        mob_df = gr.Dataframe(
                            headers=[
                                "Status",
                                "Remaining energy (kWh)",
                                "Max power (kW)",
                                "Service slots",
                                "Travel time (min)",
                                "Price ($/kWh)",
                            ],
                            value=[["available", 80.0, 40.0, 2, 12.0, 0.40]],
                            row_count=(1, "dynamic"),
                            label="Mobile Charging Units",
                        )

                query_tb = gr.Textbox(value=init_query, label="Driver Request", lines=2)
                submit_btn = gr.Button("Run SmartEV", variant="primary")

                with gr.Row():
                    decision_tb = gr.Textbox(label="Decision", interactive=False)
                    constraint_tb = gr.Textbox(label="Constraint Check", interactive=False)
                resource_tb = gr.Textbox(label="Recommended Station / Mobile Unit", interactive=False)
                explanation_tb = gr.Textbox(label="Explanation & Validation Reason", lines=3, interactive=False)
                metrics_tb = gr.Textbox(label="Response Time & Token Count", interactive=False)
                agent_steps_md = gr.Markdown(label="Agent Contributions")

                with gr.Accordion("Technical details", open=False):
                    scenario_json = gr.Code(value=init_summary, language="json", label="Synthetic Scenario Facts")
                    output_json = gr.Code(language="json", label="Raw Structured Output & Trace")

                source_radio.change(
                    fn=on_source_change,
                    inputs=[source_radio],
                    outputs=[bench_group, custom_group],
                )
                category_radio.change(
                    fn=on_category_change,
                    inputs=[category_radio],
                    outputs=[case_dd, query_tb, scenario_json, case_desc_tb],
                )
                case_dd.change(
                    fn=on_case_change,
                    inputs=[case_dd],
                    outputs=[query_tb, scenario_json, case_desc_tb],
                )
                submit_btn.click(
                    fn=on_submit,
                    inputs=[
                        source_radio,
                        case_dd,
                        query_tb,
                        arm_radio,
                        cur_soc_nb,
                        tgt_soc_nb,
                        cap_kwh_nb,
                        max_kw_nb,
                        conn_dd,
                        max_travel_nb,
                        max_price_nb,
                        allow_mob_cb,
                        st_chg_df,
                        gz_cap_nb,
                        gz_load_nb,
                        mob_df,
                    ],
                    outputs=[
                        decision_tb,
                        resource_tb,
                        constraint_tb,
                        explanation_tb,
                        metrics_tb,
                        agent_steps_md,
                        output_json,
                    ],
                )
    return demo


def main() -> None:
    """Launch the local Gradio demo on 127.0.0.1 without public sharing."""
    app = build_gradio_app()
    app.launch(server_name="127.0.0.1", share=False)


if __name__ == "__main__":
    main()
