import sqlite3
from contextlib import closing
from datetime import date, datetime

import pytest

from llmrunplanner.domain import HrSensor
from llmrunplanner.ingest import backfill_hr_sensor as backfill_module
from llmrunplanner.storage.sqlite import (
    connect,
    load_activities,
    save_activity,
    save_athlete,
    set_activity_hr_sensor,
)
from ..factories import make_activity, make_athlete, make_samples

_OLD_ACTIVITY_DDL = """
CREATE TABLE activity (
    id TEXT PRIMARY KEY,
    athlete_id TEXT NOT NULL REFERENCES athlete(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    start_time INTEGER NOT NULL,
    utc_offset_s INTEGER NOT NULL,
    local_date TEXT NOT NULL,
    duration_s INTEGER NOT NULL,
    distance_m REAL NOT NULL,
    sub_sport TEXT NOT NULL,
    has_hr INTEGER NOT NULL,
    has_gps INTEGER NOT NULL,
    garmin_activity_id TEXT,
    file_hash TEXT
);
"""

_CUTOFF = date(2030, 1, 1)


def _columns(conn):
    return [r[1] for r in conn.execute("PRAGMA table_info(activity)")]


@pytest.mark.parametrize("sensor", [HrSensor.CHEST_STRAP, HrSensor.OPTICAL, None])
def test_round_trip(conn, sensor):
    save_athlete(conn, make_athlete())
    activity = make_activity(date(2024, 5, 1), hr_sensor=sensor)
    save_activity(conn, activity, make_samples([(3, 3.0, 140)]))
    loaded = load_activities(conn, "a1", _CUTOFF)
    assert [a.hr_sensor for a in loaded] == [sensor]


def test_migration_of_pre_step_database(tmp_path):
    path = tmp_path / "old.sqlite"
    old = sqlite3.connect(path)
    old.executescript(
        "CREATE TABLE athlete (id TEXT PRIMARY KEY, label TEXT NOT NULL, source TEXT NOT NULL, "
        "sex TEXT NOT NULL, birth_year INTEGER NOT NULL, hr_rest_override INTEGER, "
        "hr_max_override INTEGER);" + _OLD_ACTIVITY_DDL
    )
    old.execute("INSERT INTO athlete VALUES ('a1', 'x', 'import', 'M', 1990, NULL, NULL)")
    ts = int(datetime(2024, 5, 1, 8).timestamp())
    old.execute(
        "INSERT INTO activity VALUES ('old1', 'a1', 'import', ?, 0, '2024-05-01', 3600, 10000.0, "
        "'street', 1, 1, NULL, NULL)",
        (ts,),
    )
    old.commit()
    old.close()
    with closing(sqlite3.connect(path)) as raw:
        assert "hr_sensor" not in _columns(raw)

    conn = connect(path)
    try:
        assert "hr_sensor" in _columns(conn)
        loaded = load_activities(conn, "a1", _CUTOFF)
        assert [(a.id, a.hr_sensor) for a in loaded] == [("old1", None)]
    finally:
        conn.close()


def test_connect_twice_is_idempotent(tmp_path):
    path = tmp_path / "t.sqlite"
    connect(path).close()
    conn = connect(path)
    try:
        assert _columns(conn).count("hr_sensor") == 1
    finally:
        conn.close()


def test_set_activity_hr_sensor(conn):
    save_athlete(conn, make_athlete())
    save_activity(conn, make_activity(date(2024, 5, 1), id="x"), make_samples([(3, 3.0, 140)]))
    set_activity_hr_sensor(conn, "x", HrSensor.CHEST_STRAP)
    assert load_activities(conn, "a1", _CUTOFF)[0].hr_sensor == HrSensor.CHEST_STRAP


def _save_with_garmin_id(conn, day, activity_id, garmin_id, has_hr=True, sensor=None):
    activity = make_activity(day, id=activity_id, has_hr=has_hr, hr_sensor=sensor)
    activity = activity.model_copy(update={"garmin_activity_id": garmin_id})
    save_activity(conn, activity, make_samples([(3, 3.0, 140)]))


def test_backfill(conn, tmp_path, monkeypatch):
    save_athlete(conn, make_athlete())
    _save_with_garmin_id(conn, date(2024, 5, 1), "strap", "101")
    _save_with_garmin_id(conn, date(2024, 5, 2), "watch", "102")
    _save_with_garmin_id(conn, date(2024, 5, 3), "nohr", "103", has_hr=False)
    _save_with_garmin_id(conn, date(2024, 5, 4), "gone", "104")
    _save_with_garmin_id(conn, date(2024, 5, 5), "broken", "105")
    _save_with_garmin_id(conn, date(2024, 5, 6), "done", "106", sensor=HrSensor.OPTICAL)
    for name in ("101", "102", "103", "105", "106"):
        (tmp_path / f"{name}.fit").write_bytes(b"x")

    def fake_decode(path):
        if not path.exists():
            raise FileNotFoundError(path)
        if path.stem == "105":
            raise ValueError("uszkodzony")
        if path.stem == "101":
            return {"device_info_mesgs": [{"antplus_device_type": "heart_rate"}]}
        return {"device_info_mesgs": [{"device_type": "gps"}]}

    monkeypatch.setattr(backfill_module, "_decode_messages", fake_decode)

    # 101 pasek, 102 optyczny, 103 bez tętna -> pomijana (nie liczy się),
    # 104 i 105 brak/uszkodzony -> missing; 106 już uzupełniona, pomijana.
    updated, missing = backfill_module.backfill_hr_sensor(conn, tmp_path)
    assert (updated, missing) == (2, 2)
    got = {a.id: a.hr_sensor for a in load_activities(conn, "a1", _CUTOFF)}
    assert got == {
        "strap": HrSensor.CHEST_STRAP,
        "watch": HrSensor.OPTICAL,
        "nohr": None,
        "gone": None,
        "broken": None,
        "done": HrSensor.OPTICAL,
    }
