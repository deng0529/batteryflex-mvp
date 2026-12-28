"""Verify mobile schedules locally. Use --publish to append them to the mobile-only table."""

import argparse
from itertools import combinations

import numpy as np
import pandas as pd

from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.matching import availability, dispatch_match, match_scenario, schedule_key
from batteryflex.mobile_feedback import VERSION, compare_feedback, prepare
from batteryflex.storage.bootstrap import load_prepared
from batteryflex.storage.dispatch_runs import (
    load_saved_run,
    replay_load,
    resolve_inputs,
    saved_portfolio,
)
from batteryflex.storage.mobile_schedules import publish
from batteryflex.storage.mobile_views import publish_views, summary
from batteryflex.storage.repository import canonical
from batteryflex.storage.settings import runtime_repository
from batteryflex.ui.neso_events import reviewed_selection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    repo, _ = runtime_repository()
    if repo is None:
        raise ValueError("Connect the reviewed database before preparing the demo.")
    if args.publish:
        repo.require_owner()
    pid, p = saved_portfolio(repo)
    assets = event_start_batteries(p.batteries)
    events, samples, _ = reviewed_selection()
    views = []
    saved = {}
    schedules = {}
    for e in events:
        resolved, ref, timeline, steps, pred = resolve_inputs(repo, e, samples, "LightGBM")
        ref.update(
            portfolio_id=pid,
            assumed_export_caps_kw={
                b.household_id: b.discharge_limit_kw
                for b in assets
                if b.participating and b.export_limit_kw is None
            },
        )
        s = standard_scenario(assets, tuple(range(len(steps))))
        benchmark = load_saved_run(repo, s, "MILP", ref)
        if not benchmark:
            raise ValueError("Missing verified MILP benchmark")
        first = steps[0]
        if first < 1 or timeline[first] - timeline[first - 1] != pd.Timedelta(minutes=30):
            raise ValueError("Previous forecast interval unavailable")
        readings = replay_load(repo, resolved.dataset_id, timeline[[first - 1, *steps]])
        previous = readings[0]
        saved.update(prepare(s, benchmark, (previous, pred[first - 1])))
        runs = compare_feedback(s, benchmark, saved)
        if not np.array_equal(readings[1:], benchmark["realized"]["load_kw"]):
            raise ValueError("Saved benchmark readings have changed")
        forecast = pred[[first - 1, *steps]]
        event_id = e["internal_scenario_id"]
        active = [i for i, b in enumerate(assets) if b.participating]
        for n in range(1, len(active) + 1):
            for selected in combinations(active, n):
                scenario = match_scenario(assets, len(steps), selected)
                if sum(p for _, p in availability(scenario)) + 1e-6 < scenario.target_kw:
                    continue
                key = schedule_key(scenario, readings, forecast)
                actions = {}
                schedules[event_id, key] = actions
                for method in ("MPC", "MILP"):
                    d = dispatch_match(scenario, readings, method, forecast)
                    power = np.subtract(d["charge_kw"], d["discharge_kw"])
                    actions[method] = power.tolist()
                    replay = dispatch_match(scenario, readings, method, forecast, {key: actions})
                    if not np.isclose(replay["objective"], d["objective"]):
                        raise ValueError("Dispatch replay mismatch")
        full_key = schedule_key(s, readings, forecast)
        stored = {full_key: schedules[event_id, full_key]}
        comparison = {}
        for method, run in runs.items():
            replay = dispatch_match(s, readings, method, forecast, stored)
            comparison[method] = summary(replay)
            if not np.isclose(replay["objective"], run["realized"]["objective"]):
                raise ValueError("Comparison does not match the verified benchmark")
        views.append(
            (
                event_id,
                VERSION,
                e["source_records_sha256"],
                resolved.dataset_id,
                pid,
                ref["predictions_id"],
                full_key,
                canonical(readings.tolist()),
                canonical(forecast.tolist()),
                canonical(comparison),
            )
        )
        print(
            e["delivery_date"], [round(r["realized"]["objective"] * 100, 2) for r in runs.values()]
        )
    print("Verified schedules:", len(schedules))
    if args.publish:
        frame, _, selected, _, _ = load_prepared(repo)
        publish(repo, schedules)
        publish_views(repo, views, frame, selected.household_id.tolist())
        print("Mobile schedules published")


if __name__ == "__main__":
    main()
