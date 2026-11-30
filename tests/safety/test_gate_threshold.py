from datetime import timedelta

from llmrunplanner.domain import Distance, GateStatus, Goal
from llmrunplanner.metrics.hr_quality import valid_hr_mask
from llmrunplanner.metrics.threshold import estimate_threshold
from llmrunplanner.safety import HEALTH_QUESTIONS, run_gate

from ..factories import run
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


def test_estimator_hr_issues_reach_the_gate_reason():
    # tylko 2 Aktywności z ciągłym 20-minutowym pomiarem tętna -> estymator zwraca tętno progowe None z powodem
    items = []
    for days in (10, 20):
        a, s = run(DATA_CUTOFF - timedelta(days=days), [(1300, 3.0, 170)])
        items.append((a, s, valid_hr_mask(s)))
    th = estimate_threshold(items, 190, 50, DATA_CUTOFF)
    assert th.hr_bpm is None
    assert th.hr_issues and "Za mało Aktywności z ciągłym 20-minutowym pomiarem tętna" in th.hr_issues[0]
    summary, metrics = gate_inputs(threshold=th)
    result = run_gate(NO, GOAL, summary, metrics)
    assert result.status == GateStatus.STOP
    assert any(th.hr_issues[0] in r for r in result.reasons)
