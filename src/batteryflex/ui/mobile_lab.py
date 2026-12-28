"""One event, one baseline and three comparable controllers."""

from collections.abc import Callable

import numpy as np
import pandas as pd
import streamlit as st

from batteryflex.dispatch import METHODS, Scenario
from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.matching import dispatch_match
from batteryflex.storage import mobile_views
from batteryflex.storage.dispatch_runs import saved_portfolio
from batteryflex.storage.mobile_schedules import load_schedules
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui.dispatch import (
    _actual,
    _event_window,
    _forecast,
)


def cost_terms(d: dict, s: Scenario) -> tuple[float, ...]:
    """Signed event contributions in pence, including configured weights."""
    _, missed, wear, end = d["weighted_terms"]
    return tuple(
        100 * x
        for x in (
            d["import_cost_gbp"] * s.weights[0],
            -d["export_revenue_gbp"] * s.weights[0],
            wear,
            missed,
            end,
        )
    )


def conclusion(replay: dict) -> str:
    eligible = {
        m: round(d["objective"] * 100, 2) for m, d in replay.items() if d["status"] == "MET"
    }
    if not eligible:
        return "No method met the full request in every interval."
    best = min(eligible.values())
    winners = [m for m, v in eligible.items() if v == best]
    if len(winners) > 1:
        names = "All three methods" if len(winners) == 3 else " and ".join(winners)
        return f"{names} met the request and tied at {best:.2f}p after rounding."
    winner = winners[0]
    if len(eligible) == 1:
        return f"Only {winner} met the full request. Its modelled cost was {best:.2f}p."
    return f"**{winner}** met the target at the lowest cost (**{best:.2f}p**)."


def cost_comparison(replay: dict, s: Scenario) -> None:
    methods = METHODS
    labels = [
        "Target met",
        "Electricity bought",
        "Electricity sold",
        "Battery wear",
        "Missed delivery",
        "Low final charge",
        "Total cost",
    ]
    columns = {}
    for m in methods:
        d = replay[m]
        pct = d["fulfilment_pct"]
        target = "N/A" if pct is None else f"{pct:.1f}%".replace(".0%", "%")
        if target == "100%" and d["status"] != "MET":
            target = "&lt;100%"
        values = (*cost_terms(d, s), 100 * d["objective"])
        columns[m] = [target, *[f"{x:.2f}" if abs(x) >= 0.005 else "0.00" for x in values]]
    body = ""
    for i, label in enumerate(labels):
        cells = "".join(f"<td>{columns[m][i]}</td>" for m in methods)
        body += f'<tr><th scope="row">{label}</th>{cells}</tr>'
    st.html(
        """<style>
    table.eventcost{width:100%;font-variant-numeric:tabular-nums;border-collapse:collapse}
    .eventcost :is(th,td){font-size:clamp(12px,3.5vw,15px);padding:8px 4px;
        line-height:1.25;text-align:right;border:0;border-bottom:1px solid #dae4e9}
    .eventcost th:first-child{text-align:left}
    .eventcost tbody th{font-weight:400}
    .eventcost thead{background:#eef4f6;color:#112943}
    .eventcost tbody tr:last-child :is(th,td){background:#dff3ed;color:#07594f;
        font-weight:700;border-top:2px solid #087468}
    </style><table class="eventcost" aria-label="Event costs in pence and target met">
    <thead><tr><th>Event (pence)</th><th>RBC</th><th>MPC</th><th>MILP</th></tr></thead>
    <tbody>"""
        + body
        + "</tbody></table>"
    )
    st.markdown("100% means full delivery every half-hour. " + conclusion(replay))
    st.markdown("""
**How to read total cost**

The model adds electricity purchases, battery wear and penalties for missed delivery
or low final charge. It then subtracts the value of electricity sold to the grid.

- **Above zero** · Sales covered only part of the cost. +0.16p means 0.16p remained.
- **Zero** · Sales exactly covered the costs.
- **Below zero** · Sales exceeded the costs. −16.84p means a surplus of 16.84p.

These are simulated event costs in pence. They exclude the earlier cost of charging
the batteries, so a surplus alone does not establish a profit.

**Key findings across five events**

In the five reference replays, all three methods met 100% of every request.
RBC had the lowest total cost in all five.

MILP can reserve energy for later demand peaks or higher electricity prices.
MPC revises that plan as demand changes. Planning can help when batteries have
limited energy or competing demands. Adding more homes alone does not guarantee savings.
""")


def lab(select_event: Callable) -> None:
    key, e, samples, rows = select_event(comparison=True)
    repo, _ = runtime_repository()
    if repo is None:
        st.info("Connect the BatteryFlex database to compare results.")
        return
    storage = str(getattr(repo.db, "endpoint", getattr(repo.db, "path", repo.objects.cache)))
    _, p = saved_portfolio(repo)
    assets = event_start_batteries(p.batteries)
    if not repo.writable:
        full = standard_scenario(assets, tuple(range(len(rows))))
        view = mobile_views.snapshot(repo, e, full)
        if view is not None:
            cost_comparison(view[2], full)
            return
    resolved, _, timeline, steps, pred = _forecast(repo, storage, key, e, samples, "LightGBM")
    first = steps[0]
    previous_prediction = pred[first - 1] if first > 0 else None
    timeline, pred, steps = _event_window(timeline, pred, steps)
    s = standard_scenario(assets, steps)
    if previous_prediction is None:
        raise ValueError("Previous forecast interval unavailable")
    window = timeline.insert(0, timeline[0] - pd.Timedelta(minutes=30))
    readings = _actual(repo, storage, resolved.dataset_id, tuple(window))
    forecast = np.vstack((previous_prediction, pred))
    saved = None if repo.writable else load_schedules(repo, key, s, readings, forecast)
    replay = {m: dispatch_match(s, readings, m, forecast, saved) for m in METHODS}
    cost_comparison(replay, s)
