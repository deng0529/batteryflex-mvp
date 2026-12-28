"""Small, immutable projections for public mobile reads. Only the preparation CLI writes."""

import json

import numpy as np
import pandas as pd

from batteryflex.dispatch import Scenario
from batteryflex.matching import schedule_key
from batteryflex.mobile_feedback import VERSION
from batteryflex.storage.database import query
from batteryflex.storage.repository import Repository, canonical

FIELDS = (
    "objective",
    "status",
    "fulfilment_pct",
    "weighted_terms",
    "import_cost_gbp",
    "export_revenue_gbp",
)


def summary(result: dict) -> dict:
    return {k: np.asarray(result[k]).tolist() for k in FIELDS}


def publish_views(
    repo: Repository, events: list[tuple], frame: pd.DataFrame, homes: list[str]
) -> None:
    repo.require_owner()
    dataset = repo.setting("dataset")
    statements = [
        (
            """CREATE TABLE IF NOT EXISTS mobile_event_replays (
        event_id TEXT, protocol TEXT, source_hash TEXT, dataset TEXT, portfolio TEXT,
        predictions TEXT, input_key TEXT, readings_kw TEXT, forecasts_kw TEXT, comparison_json TEXT,
        PRIMARY KEY(event_id,protocol,source_hash,dataset,portfolio,predictions,input_key))""",
            (),
        ),
        (
            """CREATE TABLE IF NOT EXISTS mobile_home_profiles (
        dataset TEXT, position INTEGER, household TEXT, observations_json TEXT,
        PRIMARY KEY(dataset,household))""",
            (),
        ),
    ]
    for row in events:
        statements.append(
            (
                "INSERT INTO mobile_event_replays VALUES(?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT DO NOTHING",
                row,
            )
        )
    for i, home in enumerate(homes):
        rows = frame.loc[frame.household_id == home].sort_values("interval_start_gmt")
        if rows.empty or rows.interval_start_gmt.duplicated().any():
            raise ValueError("Invalid household time series")
        data = [
            [t.isoformat(), None if pd.isna(p) else p, None if pd.isna(e) else e]
            for t, p, e in rows[
                ["interval_start_gmt", "average_power_kw", "source_kwh"]
            ].itertuples(index=False, name=None)
        ]
        statements.append(
            (
                "INSERT INTO mobile_home_profiles VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                (dataset, i, home, canonical(data)),
            )
        )
    repo.db.batch(statements)


def profiles(repo: Repository) -> list[str]:
    rows = query(
        repo.db,
        "SELECT household FROM mobile_home_profiles WHERE dataset=? ORDER BY position",
        (repo.setting("dataset"),),
    )
    return [r["household"] for r in rows]


def profile(repo: Repository, home: str) -> pd.DataFrame:
    rows = query(
        repo.db,
        "SELECT observations_json FROM mobile_home_profiles WHERE dataset=? AND household=?",
        (repo.setting("dataset"), home),
    )
    frame = pd.DataFrame(
        json.loads(rows[0]["observations_json"]),
        columns=["interval_start_gmt", "average_power_kw", "source_kwh"],
    )
    frame["interval_start_gmt"] = pd.to_datetime(frame.interval_start_gmt, utc=True)
    return frame


def snapshot(
    repo: Repository, event: dict, full: Scenario
) -> tuple[np.ndarray, np.ndarray, dict] | None:
    rows = query(
        repo.db,
        """SELECT input_key,readings_kw,forecasts_kw,comparison_json
        FROM mobile_event_replays
        WHERE event_id=? AND protocol=? AND source_hash=?
        AND dataset=(SELECT json_extract(value_json,'$') FROM active_selections
            WHERE name='event_dataset')
        AND portfolio=(SELECT json_extract(value_json,'$') FROM active_selections
            WHERE name='portfolio')
        AND predictions IN (SELECT predictions_id FROM event_forecast_models)
        ORDER BY rowid DESC LIMIT 1""",
        (event["internal_scenario_id"], VERSION, event["source_records_sha256"]),
    )
    if not rows:
        return None
    row = rows[0]
    readings, forecast = (
        np.asarray(json.loads(row[k]), dtype=float) for k in ("readings_kw", "forecasts_kw")
    )
    if schedule_key(full, readings, forecast) != row["input_key"]:
        return None
    return readings, forecast, json.loads(row["comparison_json"])
