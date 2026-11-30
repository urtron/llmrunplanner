from datetime import date, timedelta
from functools import cache

import pytest

from llmrunplanner import storage
from llmrunplanner.domain import Distance, GateStatus, Goal
from llmrunplanner.metrics import compute_athlete_metrics
from llmrunplanner.safety import HEALTH_QUESTIONS, run_gate
from llmrunplanner.summary.build import build_history_summary

pytestmark = pytest.mark.realdata

NO = {q.id: False for q in HEALTH_QUESTIONS}
CUTOFF_REGULAR = date(2024, 9, 1)
CUTOFF_IRREGULAR = date(2025, 1, 6)


@pytest.fixture(scope="module")
def gate_inputs_for(real_db):
    @cache
    def build(cutoff: date):
        athletes = storage.list_athletes(real_db)
        n = len(athletes)
        assert n == 1, "Kopia bazy powinna zawierać dokładnie jednego Biegacza."
        athlete = athletes[0]
        activities = storage.load_activities(real_db, athlete.id, cutoff)
        samples = {a.id: storage.load_samples(real_db, a.id, cutoff) for a in activities}
        garmin = storage.load_garmin_metrics(real_db, athlete.id, cutoff)
        metrics = compute_athlete_metrics(athlete, activities, samples, garmin, cutoff)
        summary = build_history_summary(athlete, activities, metrics, metrics.daily, cutoff)
        return summary, metrics

    return build


def _goal(cutoff: date, days: int, distance: Distance = Distance.K10, target_s: int | None = None) -> Goal:
    return Goal(distance=distance, race_date=cutoff + timedelta(days=days), target_time_s=target_s)


def test_unrealistic_goal_stops_with_slower_target_proposal(gate_inputs_for):
    summary, metrics = gate_inputs_for(CUTOFF_REGULAR)
    # 69 dni = 7·10 − 1: dokładnie 10 Tygodni; 35:00 = 2100 s.
    goal = _goal(CUTOFF_REGULAR, 69, target_s=2100)
    result = run_gate(NO, goal, summary, metrics)
    assert result.status == GateStatus.STOP, (result.status, result.reasons)
    assert any("jest nierealny" in r for r in result.reasons), result.reasons
    targets = [p for p in result.proposals if p.kind == "target_time"]
    assert targets, result.proposals
    assert targets[0].target_time_s > 2100


def test_too_short_preparation_stops_with_race_date_proposal(gate_inputs_for):
    summary, metrics = gate_inputs_for(CUTOFF_REGULAR)
    # 41 dni = 7·6 − 1: 6 Tygodni, a maraton wymaga 14.
    result = run_gate(NO, _goal(CUTOFF_REGULAR, 41, Distance.M), summary, metrics)
    assert result.status == GateStatus.STOP, (result.status, result.reasons)
    assert any("wymaga co najmniej" in r for r in result.reasons), result.reasons
    assert any(p.kind == "race_date" for p in result.proposals), result.proposals


def test_cutoff_without_regular_history_stops(gate_inputs_for):
    summary, metrics = gate_inputs_for(CUTOFF_IRREGULAR)
    result = run_gate(NO, _goal(CUTOFF_IRREGULAR, 69), summary, metrics)
    assert result.status == GateStatus.STOP, (result.status, result.reasons)
    assert any(r.startswith("Historia treningowa jest poza zakresem systemu") for r in result.reasons), result.reasons


def test_control_realistic_goal_is_not_stopped(gate_inputs_for):
    summary, metrics = gate_inputs_for(CUTOFF_REGULAR)
    result = run_gate(NO, _goal(CUTOFF_REGULAR, 69), summary, metrics)
    assert result.status != GateStatus.STOP, (result.status, result.reasons)
