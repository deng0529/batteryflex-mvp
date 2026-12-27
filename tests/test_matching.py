import numpy as np
import pytest

from batteryflex.matching import availability, dispatch_match, match_scenario
from batteryflex.portfolio import default_portfolio
from batteryflex.ui.operator import allocation, capacity_line


def test_ninety_minute_capacity_display():
    scenario = match_scenario(default_portfolio().batteries, 3, tuple(range(5)))
    limits = availability(scenario)
    energy = sum(e for e, _ in limits)
    power = sum(p for _, p in limits)
    assert round(power, 2) == 21.82 and round(energy, 2) == 32.73
    assert "45.8%" in capacity_line("Power", "kW", 10, power)
    assert "45.8%" in capacity_line("Energy", "kWh", 15, energy)
    assert "Unavailable" in capacity_line("Power", "kW", 10, 0)


def test_sustained_power_and_selection():
    batteries = default_portfolio().batteries
    small = match_scenario(batteries, 2, (0,))
    assert sum(p for _, p in availability(small)) == 5
    assert all(pair == (0, 0) for pair in availability(small)[1:])
    long = match_scenario(batteries, 6, (0, 1, 2, 3, 4))
    assert sum(p for _, p in availability(long)) < 25
    assert dispatch_match(small, np.ones((3, 5)))["shortfall_kwh"] > 0
    with pytest.raises(ValueError):
        dispatch_match(small, np.ones((2, 5)))


def test_matching_conserves_energy_and_excludes_unselected_homes():
    s = match_scenario(default_portfolio().batteries, 2, (0, 1, 2, 3))
    data = dispatch_match(s, np.full((3, 5), 0.5))
    assert data["intervals_met"] == 2
    assert data["households"][-1]["discharged_kwh"] == 0
    assert data["delivered_kwh"] == pytest.approx(10)
    assert data["supplied_kwh"] + data["export_kwh"] == pytest.approx(10)
    for row in data["households"]:
        assert row["final_soc_pct"] >= 100 * s.reserve_soc
        start, output, used, sold, loss, end = allocation(row)
        assert output == pytest.approx(used + sold)
        assert end == pytest.approx(start - output - loss)
        assert loss == pytest.approx(output * (1 / s.batteries[0].discharge_efficiency - 1))


@pytest.mark.parametrize("method", ["MPC", "MILP"])
def test_selected_dispatch_replays_only_matching_homes(method):
    from batteryflex.matching import schedule_key

    assets = default_portfolio().batteries
    s = match_scenario(assets, 2, (0, 1, 2))
    readings = np.full((3, 5), 0.5)
    forecast = np.full_like(readings, 0.3)
    result = dispatch_match(s, readings, method, forecast)
    power = np.subtract(result["charge_kw"], result["discharge_kw"])
    saved = {schedule_key(s, readings, forecast): {method: power.tolist()}}
    replay = dispatch_match(s, readings, method, forecast, saved)
    assert replay["method"] == method
    assert replay["intervals_met"] == 2
    assert np.allclose(power[:, 3:], 0)
    with pytest.raises(ValueError, match="No saved schedule"):
        dispatch_match(match_scenario(assets, 2, (1, 2, 3)), readings, method, forecast, saved)
