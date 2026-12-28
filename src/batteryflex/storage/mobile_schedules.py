"""Optional, append-only mobile schedules, independent of the original schema."""

import json

import numpy as np

from batteryflex.dispatch import Scenario
from batteryflex.matching import schedule_key
from batteryflex.mobile_feedback import VERSION
from batteryflex.storage.database import query
from batteryflex.storage.repository import Repository, canonical

TABLE = "mobile_dispatch_schedules"
CREATE = f"""CREATE TABLE IF NOT EXISTS {TABLE} (
    event_id TEXT NOT NULL,
    protocol TEXT NOT NULL,
    input_key TEXT NOT NULL,
    actions_json TEXT NOT NULL,
    PRIMARY KEY (event_id, protocol, input_key)
)"""
SELECT = f"SELECT actions_json FROM {TABLE} WHERE event_id=? AND protocol=? AND input_key=?"


def load_schedules(
    repo: Repository, event_id: str, s: Scenario, readings: np.ndarray, forecast: np.ndarray
) -> dict:
    """Look up only the schedule for the exact portfolio, readings and forecast."""
    key = schedule_key(s, readings, forecast)
    rows = query(repo.db, SELECT, (event_id, VERSION, key))
    if not rows:
        raise ValueError(
            "No saved schedule matches this event and portfolio. "
            "The operator needs to publish the current mobile schedules."
        )
    actions = json.loads(rows[0]["actions_json"])
    if not isinstance(actions, dict) or not all(m in actions for m in ("MPC", "MILP")):
        raise ValueError("Incomplete mobile schedule.")
    return {key: actions}


def publish(repo: Repository, schedules: dict[tuple[str, str], dict]) -> None:
    """Explicit owner operation. Never overwrite previous event versions."""
    repo.require_owner()
    if not schedules:
        raise ValueError("No schedules to publish")
    insert = (
        f"INSERT INTO {TABLE} (event_id,protocol,input_key,actions_json) "
        "VALUES (?,?,?,?) ON CONFLICT(event_id,protocol,input_key) DO NOTHING"
    )
    statements = [(CREATE, ())]
    for (event_id, key), actions in schedules.items():
        statements.append((insert, (event_id, VERSION, key, canonical(actions))))
    repo.db.batch(statements)
