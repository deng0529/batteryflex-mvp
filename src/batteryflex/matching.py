"""Read-only matching of a simulated local share of one historical request."""

import json
from dataclasses import asdict, replace
from hashlib import sha256

import numpy as np

from batteryflex.dispatch import DT, METHODS, Scenario, _trajectory, evaluate
from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.mobile_feedback import VERSION, estimates


def match_scenario(assets: tuple, count: int, selected: tuple[int, ...]) -> Scenario:
    homes = tuple(
        replace(b, participating=b.participating and i in selected)
        for i, b in enumerate(event_start_batteries(assets))
    )
    return standard_scenario(homes, tuple(range(count)))


def availability(s: Scenario) -> list[tuple[float, float]]:
    """Deliverable AC energy and steady power over this request, before meter caps."""
    result = []
    for b in s.batteries:
        energy = (
            max(0, b.initial_soc - max(b.min_soc, s.reserve_soc))
            * b.capacity_kwh
            * b.discharge_efficiency
        )
        kw = min(b.discharge_limit_kw, energy / (DT * s.steps))
        result.append((energy, kw) if b.participating else (0.0, 0.0))
    return result


def schedule_key(s: Scenario, readings: np.ndarray, forecast: np.ndarray) -> str:
    payload = [VERSION, asdict(s), readings.tolist(), forecast.tolist()]
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def dispatch_match(
    s: Scenario,
    readings: np.ndarray,
    method: str = "RBC",
    forecast: np.ndarray | None = None,
    saved: dict | None = None,
) -> dict:
    """Includes the last completed interval immediately before the event."""
    if (
        readings.shape != (s.steps + 1, len(s.batteries))
        or not np.isfinite(readings).all()
        or np.any(readings < 0)
    ):
        raise ValueError("Complete half-hour readings are required for every home.")
    actual = readings[1:]
    if method not in METHODS:
        raise ValueError("Unknown dispatch method")
    if method == "RBC":
        last = readings[:-1]
        actions, states, _ = _trajectory(
            s, method, last, actual, None, feedback=True, estimates=last
        )
    else:
        if forecast is None or forecast.shape != readings.shape or not np.isfinite(forecast).all():
            raise ValueError("A complete aligned forecast is required.")
        f = forecast[1:]
        if saved is not None:
            record = saved.get(schedule_key(s, readings, forecast), {}).get(method)
            if record is None:
                raise ValueError("No saved schedule for this selection. Rebuild the mobile demo.")
            fixed = np.asarray(record, dtype=float)
            if fixed.shape != actual.shape or not np.isfinite(fixed).all():
                raise ValueError("Invalid saved schedule.")
            actions, states, _ = _trajectory(s, method, f, actual, fixed)
            if not np.allclose(actions, fixed, atol=1e-7, rtol=0):
                raise ValueError("Schedule exceeds the selected homes’ operating limits.")
        elif method == "MPC":
            signal = estimates(f, actual, (readings[0], forecast[0]))["MPC"]
            actions, states, _ = _trajectory(s, method, f, actual, None, estimates=signal)
        else:
            plan, _, _ = _trajectory(s, method, f, f, None)
            actions, states, _ = _trajectory(s, method, f, actual, plan)
    return {**evaluate(s, actual, actions, states), "method": method}
