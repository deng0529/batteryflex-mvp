"""Versioned mobile-only replays. The original dispatch records remain immutable."""

import json
from dataclasses import asdict
from hashlib import sha256

import numpy as np

from batteryflex.dispatch import Scenario, _trajectory, evaluate

VERSION = "completed-reading-v2"
CAUSAL = "Completed readings"
IDEAL = "Ideal feedback"
GAIN = 0.5
CONTROLLERS = ("RBC", "MPC")


def inputs(s: Scenario, benchmark: dict) -> tuple[str, np.ndarray, np.ndarray]:
    if s.simulation_mode != "EVENT_ONLY" or benchmark["method"] != "MILP":
        raise ValueError("Expected an event-only MILP benchmark")
    forecast = np.asarray(benchmark["planned"]["load_kw"], dtype=float)
    actual = np.asarray(benchmark["realized"]["load_kw"], dtype=float)
    payload = [VERSION, benchmark["fingerprint"], asdict(s), forecast.tolist(), actual.tolist()]
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), forecast, actual


def estimates(forecast: np.ndarray, actual: np.ndarray, prior: tuple) -> dict:
    """Only completed half hours may correct the first step of each new plan."""
    previous, predicted = (np.asarray(x, dtype=float) for x in prior)
    for x in (previous, predicted):
        if x.shape != forecast.shape[1:] or not np.isfinite(x).all() or (x < 0).any():
            raise ValueError("Missing or invalid half hour immediately before this event.")
    last = np.vstack([previous, actual[:-1]])
    error = last - np.vstack([predicted, forecast[:-1]])
    return {"RBC": last, "MPC": np.maximum(0, forecast + GAIN * error)}


def prepare(s: Scenario, benchmark: dict, prior: tuple | None = None) -> dict:
    key, f, a = inputs(s, benchmark)
    modes = {IDEAL: dict.fromkeys(CONTROLLERS, a)}
    if prior is not None:
        modes[CAUSAL] = estimates(f, a, prior)
    record = {}
    for mode, signals in modes.items():
        record[mode] = {
            m: _trajectory(s, m, f, a, None, feedback=True, estimates=signals[m])[0].tolist()
            for m in CONTROLLERS
        }
    if prior is not None:
        record["previous"] = [np.asarray(v).tolist() for v in prior]
    return {key: record}


def compare_feedback(s: Scenario, benchmark: dict, saved: dict, mode: str = CAUSAL) -> dict:
    key, f, a = inputs(s, benchmark)
    if key not in saved:
        raise ValueError("No matching home-first replay. Prepare the mobile demo for these inputs.")
    record = saved[key]
    if mode not in (IDEAL, CAUSAL) or mode not in record:
        raise ValueError("Prepare this replay mode before comparing controllers.")
    signals = (
        estimates(f, a, record["previous"]) if mode == CAUSAL else dict.fromkeys(CONTROLLERS, a)
    )
    results = {}
    for method in CONTROLLERS:
        actions = np.asarray(record[mode][method], dtype=float)
        if actions.shape != a.shape or not np.isfinite(actions).all():
            raise ValueError("Invalid saved battery decisions")
        applied, states, _ = _trajectory(s, method, f, a, actions)
        if not np.allclose(actions, applied, atol=1e-7, rtol=0):
            raise ValueError("Saved battery decisions violate replay constraints")
        results[method] = {
            "method": method,
            "planned": {"load_kw": signals[method].tolist()},
            "realized": evaluate(s, a, applied, states),
            "provenance": {
                "inputs": benchmark["provenance"]["inputs"],
                "protocol": VERSION,
                "timing": mode,
                "gain": GAIN if mode == CAUSAL and method == "MPC" else None,
                "method": method,
                "source": key,
            },
        }
    results["MILP"] = benchmark
    return results
