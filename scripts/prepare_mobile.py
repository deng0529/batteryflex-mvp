"""Build portable demo decisions offline from verified saved MILP inputs."""

import json
from itertools import combinations

import numpy as np
import pandas as pd

from batteryflex.dispatch_event import event_start_batteries, standard_scenario
from batteryflex.matching import availability, dispatch_match, match_scenario, schedule_key
from batteryflex.mobile_feedback import compare_feedback, prepare
from batteryflex.storage.dispatch_runs import (
    load_saved_run,
    replay_load,
    resolve_inputs,
    saved_portfolio,
)
from batteryflex.storage.settings import ROOT, runtime_repository
from batteryflex.ui.neso_events import reviewed_selection


def main() -> None:
    repo, _ = runtime_repository()
    if repo is None:
        raise ValueError("Connect the reviewed database before preparing the demo.")
    pid, p = saved_portfolio(repo)
    assets = event_start_batteries(p.batteries)
    events, samples, _ = reviewed_selection()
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
        previous = replay_load(repo, resolved.dataset_id, timeline[first - 1 : first])[0]
        saved.update(prepare(s, benchmark, (previous, pred[first - 1])))
        runs = compare_feedback(s, benchmark, saved)
        readings = np.vstack([previous, benchmark["realized"]["load_kw"]])
        forecast = pred[[first - 1, *steps]]
        active = [i for i, b in enumerate(assets) if b.participating]
        for n in range(1, len(active) + 1):
            for selected in combinations(active, n):
                scenario = match_scenario(assets, len(steps), selected)
                if sum(p for _, p in availability(scenario)) + 1e-6 < scenario.target_kw:
                    continue
                key = schedule_key(scenario, readings, forecast)
                schedules[key] = {}
                for method in ("MPC", "MILP"):
                    d = dispatch_match(scenario, readings, method, forecast)
                    power = np.subtract(d["charge_kw"], d["discharge_kw"])
                    schedules[key][method] = power.tolist()
                    replay = dispatch_match(scenario, readings, method, forecast, schedules)
                    if not np.isclose(replay["objective"], d["objective"]):
                        raise ValueError("Dispatch replay mismatch")
        print(e["delivery_date"], [round(r["realized"]["import_kwh"], 6) for r in runs.values()])
    path = ROOT / "outputs/mobile_feedback.toml"
    path.parent.mkdir(exist_ok=True)
    path.with_suffix(".tmp").write_text(
        "[mobile_feedback]\nrecords = '"
        + json.dumps(saved, separators=(",", ":"))
        + "'\n"
        + "schedules = '"
        + json.dumps(schedules, separators=(",", ":"))
        + "'\n",
        encoding="utf8",
    )
    path.with_suffix(".tmp").replace(path)


if __name__ == "__main__":
    main()
