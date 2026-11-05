from datetime import date, timedelta

import pytest

from llmrunplanner.metrics import compute_athlete_metrics
from llmrunplanner.storage.sqlite import load_activities, load_samples, save_activity, save_athlete
from llmrunplanner.summary.build import build_history_summary

from .factories import make_athlete, run

CUTOFF = date(2024, 9, 1)
PIECES = [(1500, 3.0, 150)]


def test_load_activities_returns_only_runs_before_cutoff(conn):
    save_athlete(conn, make_athlete())
    for offset in (-1, 0, 1):
        a, s = run(CUTOFF + timedelta(days=offset), PIECES)
        save_activity(conn, a, s)
    loaded = load_activities(conn, "a1", CUTOFF)
    assert [a.local_date for a in loaded] == [CUTOFF - timedelta(days=1)]


def test_load_samples_refuses_run_on_cutoff_day(conn):
    save_athlete(conn, make_athlete())
    a, s = run(CUTOFF, PIECES)
    save_activity(conn, a, s)
    with pytest.raises(LookupError):
        load_samples(conn, a.id, CUTOFF)


def _history():
    athlete = make_athlete(hr_max_override=190, hr_rest_override=50)
    before, before_s = run(CUTOFF - timedelta(days=3), PIECES)
    on_cutoff, on_cutoff_s = run(CUTOFF, PIECES)
    return athlete, before, before_s, on_cutoff, on_cutoff_s


def test_compute_athlete_metrics_rejects_activity_on_cutoff_day():
    athlete, before, before_s, on_cutoff, on_cutoff_s = _history()
    samples = {before.id: before_s, on_cutoff.id: on_cutoff_s}
    with pytest.raises(ValueError, match="Data odcięcia"):
        compute_athlete_metrics(athlete, [before, on_cutoff], samples, [], CUTOFF)


def test_build_history_summary_rejects_activity_on_cutoff_day_and_early_as_of():
    athlete, before, before_s, on_cutoff, _ = _history()
    metrics = compute_athlete_metrics(athlete, [before], {before.id: before_s}, [], CUTOFF)
    assert metrics.daily[-1].date == CUTOFF - timedelta(days=1)
    with pytest.raises(ValueError, match="Aktywności zawierają dni"):
        build_history_summary(athlete, [before, on_cutoff], metrics, metrics.daily, CUTOFF)
    with pytest.raises(ValueError, match="Dzień stanu"):
        build_history_summary(athlete, [before], metrics, metrics.daily, CUTOFF - timedelta(days=1))
