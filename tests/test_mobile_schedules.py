"""Mobile-only schedule lookup and isolation from original database records."""

import numpy as np
import pytest

from batteryflex.matching import match_scenario, schedule_key
from batteryflex.portfolio import default_portfolio
from batteryflex.storage.database import SQLiteDatabase, query
from batteryflex.storage.mobile_schedules import load_schedules, publish
from batteryflex.storage.objects import Objects
from batteryflex.storage.repository import Repository


def test_mobile_table_is_separate_append_only_and_matches_exact_inputs(tmp_path):
    db = SQLiteDatabase(tmp_path / "test.sqlite", create=True)
    owner = Repository(db, Objects(tmp_path))
    demo = Repository(db, Objects(tmp_path, read_only=True), writable=False)
    db.batch([("CREATE TABLE original(id INTEGER)", ()), ("INSERT INTO original VALUES(7)", ())])
    s = match_scenario(default_portfolio().batteries, 2, tuple(range(5)))
    a = np.ones((3, 5))
    key = schedule_key(s, a, a)
    actions = dict.fromkeys(("MPC", "MILP"), np.zeros((2, 5)).tolist())
    rows = {("evt", key): actions}
    with pytest.raises(ValueError, match="owner"):
        publish(demo, rows)
    publish(owner, rows)
    publish(owner, {("evt", key): dict.fromkeys(actions, np.ones((2, 5)).tolist())})
    assert load_schedules(demo, "evt", s, a, a) == {key: actions}
    for event, load, pred in [("other", a, a), ("evt", a + 1, a), ("evt", a, a + 1)]:
        with pytest.raises(ValueError, match="No saved schedule"):
            load_schedules(demo, event, s, load, pred)
    assert query(db, "SELECT * FROM original") == [{"id": 7}]
    assert query(db, "SELECT count(*) AS n FROM mobile_dispatch_schedules") == [{"n": 1}]


def test_mobile_views_roundtrip_and_invalidation(tmp_path):
    import pandas as pd

    from batteryflex.mobile_feedback import VERSION
    from batteryflex.storage.mobile_views import profile, profiles, publish_views, snapshot
    from batteryflex.storage.repository import canonical

    db = SQLiteDatabase(tmp_path / "views.sqlite", create=True)
    owner = Repository(db, Objects(tmp_path))
    demo = Repository(db, Objects(tmp_path, read_only=True), writable=False)
    db.batch(
        [
            ("CREATE TABLE active_selections(name TEXT PRIMARY KEY,value_json TEXT)", ()),
            ("CREATE TABLE event_forecast_models(predictions_id TEXT)", ()),
            ("INSERT INTO event_forecast_models VALUES('pred')", ()),
        ]
    )
    for name in ("dataset", "event_dataset", "portfolio"):
        owner.set_active(name, name)
    s = match_scenario(default_portfolio().batteries, 2, tuple(range(5)))
    a = np.ones((3, 5))
    data = canonical(a.tolist())
    event = {"internal_scenario_id": "evt", "source_records_sha256": "hash"}
    row = (
        "evt",
        VERSION,
        "hash",
        "event_dataset",
        "portfolio",
        "pred",
        schedule_key(s, a, a),
        data,
        data,
        '{"RBC":1}',
    )
    frame = pd.DataFrame(
        dict(
            household_id=["A", "A"],
            interval_start_gmt=pd.date_range("2025-01-01", periods=2, freq="30min", tz="UTC"),
            average_power_kw=[1, np.nan],
            source_kwh=[0.5, np.nan],
        )
    )
    with pytest.raises(ValueError, match="owner"):
        publish_views(demo, [row], frame, ["A"])
    for _ in range(2):
        publish_views(owner, [row], frame, ["A"])
    assert profiles(demo) == ["A"]
    assert profile(demo, "A").source_kwh.isna().tolist() == [False, True]
    assert snapshot(demo, event, s)[2] == {"RBC": 1}
    assert snapshot(demo, dict(event, source_records_sha256="other"), s) is None
    owner.set_active("portfolio", "new")
    assert snapshot(demo, event, s) is None
    assert query(db, "SELECT COUNT(*) AS n FROM mobile_event_replays") == [{"n": 1}]
