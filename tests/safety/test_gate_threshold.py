from datetime import timedelta

from llmrunplanner.domain import Distance, GateStatus, Goal
from llmrunplanner.safety import HEALTH_QUESTIONS, run_gate

from .builders import DATA_CUTOFF, default_threshold, gate_inputs

NO = {q.id: False for q in HEALTH_QUESTIONS}
GOAL = Goal(distance=Distance.K10, race_date=DATA_CUTOFF + timedelta(days=7 * 10 - 1))


def test_builder_defaults_pass_gate():
    summary, metrics = gate_inputs()
    result = run_gate(NO, GOAL, summary, metrics)
    assert result.status == GateStatus.OK
    assert result.weeks == 10
    assert result.predicted_time_s == 3000


def test_builder_without_prediction_has_none():
    summary, metrics = gate_inputs(prediction_10k_s=None)
    assert metrics.predictions == []


def test_missing_threshold_hr_names_the_cause():
    th = default_threshold().model_copy(update={"hr_bpm": None, "hr_issues": ["Za mało Aktywności."]})
    summary, metrics = gate_inputs(threshold=th)
    result = run_gate(NO, GOAL, summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons == [
        "Brak wiarygodnego tętna progowego: Za mało Aktywności. "
        "Stref tętna nie da się wyznaczyć, więc Plan nie powstaje."
    ]


def test_missing_threshold_pace_keeps_existing_text():
    th = default_threshold().model_copy(update={"pace_s_per_km": None})
    summary, metrics = gate_inputs(threshold=th)
    result = run_gate(NO, GOAL, summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons == ["Brak wiarygodnego Progu: Stref nie da się przeliczyć na tempa, więc Plan nie powstaje."]


def test_both_missing_gives_pace_reason_first():
    th = default_threshold().model_copy(update={"pace_s_per_km": None, "hr_bpm": None, "hr_issues": ["X."]})
    summary, metrics = gate_inputs(threshold=th)
    reasons = run_gate(NO, GOAL, summary, metrics).reasons
    assert len(reasons) == 2
    assert reasons[0].startswith("Brak wiarygodnego Progu")
    assert "tętna progowego" in reasons[1]
