import numpy as np
import pytest

from batteryflex.dispatch import _home_first, run_dispatch
from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.mobile_feedback import IDEAL, compare_feedback, estimates, prepare
from batteryflex.portfolio import default_portfolio


def test_home_first_limits_and_small_request():
    load = np.array([3.0, 1.0, 0.0])
    power = np.array([4.0, 4.0, 4.0])
    np.testing.assert_allclose(_home_first(power, load, 2), [1.5, 0.5, 0])
    np.testing.assert_allclose(_home_first(power, load, 4), [3, 1, 0])
    np.testing.assert_allclose(_home_first(power, load, 20), power)
    np.testing.assert_allclose(_home_first(power * 0, load, 5), power * 0)
    result = _home_first(power, load, 6)
    assert result.sum() == pytest.approx(6)
    assert np.all(result >= load) and np.all(result <= power)


def test_feedback_uses_current_demand_without_future_observations():
    assets = event_start_batteries(default_portfolio().batteries)
    s = standard_scenario(assets, (0, 1))
    f = np.full((2, 5), 0.2)
    a = f.copy()
    a[0, 0] = 3.0
    first = []
    for future in [0.2, 3.0]:
        a[1, 2] = future
        base = run_dispatch(s, "MILP", f, a)
        base.update(fingerprint="benchmark", provenance={"inputs": {}})
        saved = prepare(s, base)
        results = compare_feedback(s, base, saved, IDEAL)
        assert results["MILP"] is base
        first.append([])
        for m in ("RBC", "MPC"):
            d = results[m]["realized"]
            assert d["portfolio_import_kw"][0] < 1e-6
            assert d["shortfall_kwh"] < 1e-6
            first[-1].append(d["discharge_kw"][0])
        with pytest.raises(ValueError, match="No matching"):
            compare_feedback(s, {**base, "fingerprint": "changed"}, saved)
    np.testing.assert_allclose(*first)


def test_completed_readings_and_correction():
    f = np.array([[0.5, 0.1], [0.6, 0.8]])
    a = np.array([[0.9, 0.2], [0.7, 0.5]])
    prior = (np.array([0.7, 0.1]), np.array([0.4, 0.9]))
    signal = estimates(f, a, prior)
    np.testing.assert_allclose(signal["RBC"], [[0.7, 0.1], [0.9, 0.2]])
    np.testing.assert_allclose(signal["MPC"], [[0.65, 0], [0.8, 0.85]])


def test_current_and_future_demand_cannot_change_first_plan():
    s = standard_scenario(event_start_batteries(default_portfolio().batteries), (0, 1))
    f = np.full((2, 5), 0.4)
    prior = (f[0], f[0])
    first = []
    for reading in (0.2, 3.0):
        a = f.copy()
        a[:, 0] = reading
        base = run_dispatch(s, "MILP", f, a)
        base.update(fingerprint="benchmark", provenance={"inputs": {}})
        runs = compare_feedback(s, base, prepare(s, base, prior))
        first.append([runs[m]["realized"]["discharge_kw"][0] for m in ("RBC", "MPC")])
        assert runs["MILP"] is base
        assert runs["RBC"]["planned"]["load_kw"][1][0] == reading
    np.testing.assert_allclose(*first)
