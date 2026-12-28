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
