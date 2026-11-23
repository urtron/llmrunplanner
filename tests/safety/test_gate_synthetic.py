from datetime import timedelta

import pytest

from llmrunplanner.domain import Distance, GateStatus, Goal
from llmrunplanner.safety import HEALTH_QUESTIONS, run_gate
from llmrunplanner.safety.params import MIN_WEEKS

from .builders import DATA_CUTOFF, gate_inputs

NO = {q.id: False for q in HEALTH_QUESTIONS}


def _race(weeks: int):
    # Data startu = dzień stanu + 7·N − 1 daje dokładnie N Tygodni.
    return DATA_CUTOFF + timedelta(days=7 * weeks - 1)


def _goal(weeks: int = 10, target_s: int | None = None, distance: Distance = Distance.K10) -> Goal:
    return Goal(distance=distance, race_date=_race(weeks), target_time_s=target_s)


def _apply(goal: Goal, result) -> Goal:
    target, race = goal.target_time_s, goal.race_date
    for p in result.proposals:
        if p.kind == "target_time":
            target = p.target_time_s
            if p.race_date is not None:
                race = p.race_date
        else:
            race = p.race_date
    return Goal(distance=goal.distance, race_date=race, target_time_s=target)


@pytest.mark.parametrize("qid", [q.id for q in HEALTH_QUESTIONS])
def test_single_yes_answer_stops_with_medical_reason(qid):
    summary, metrics = gate_inputs()
    result = run_gate({**NO, qid: True}, _goal(), summary, metrics)
    assert result.status == GateStatus.STOP
    assert len(result.reasons) == 1
    assert result.reasons[0].startswith("Odpowiedź twierdząca w Ankiecie zdrowotnej")
    assert "lekarz" in result.reasons[0]
    assert result.proposals == []


def test_all_yes_answers_stop_without_proposals():
    summary, metrics = gate_inputs()
    result = run_gate({q.id: True for q in HEALTH_QUESTIONS}, _goal(), summary, metrics)
    assert result.status == GateStatus.STOP
    assert len(result.reasons) == 1
    assert result.proposals == []


def test_missing_answer_raises_value_error_naming_it():
    summary, metrics = gate_inputs()
    answers = {k: v for k, v in NO.items() if k != "q7"}
    with pytest.raises(ValueError, match="q7"):
        run_gate(answers, _goal(), summary, metrics)


@pytest.mark.parametrize("days_before", [0, 5])
def test_race_date_not_after_as_of_stops(days_before):
    summary, metrics = gate_inputs()
    goal = Goal(distance=Distance.K10, race_date=DATA_CUTOFF - timedelta(days=days_before))
    result = run_gate(NO, goal, summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons == ["Data startu musi być późniejsza niż Dzień stanu."]
    assert result.proposals == []


def test_five_weeks_is_below_plan_minimum():
    # 5 < PLAN_MIN_WEEKS (6); 10K wymaga 8, więc propozycja startu po 8 Tygodniach: as_of + 7·8 − 1 = +55 dni.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(5), summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.weeks == 5
    assert result.reasons == ["Do startu zostało 5 pełnych Tygodni, a Plan trwa co najmniej 6 Tygodni."]
    assert [p.kind for p in result.proposals] == ["race_date"]
    assert result.proposals[0].race_date == DATA_CUTOFF + timedelta(days=55)


def test_one_week_uses_singular_form():
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(1), summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons == ["Do startu został 1 pełny Tydzień, a Plan trwa co najmniej 6 Tygodni."]
    assert result.proposals[0].race_date == DATA_CUTOFF + timedelta(days=55)


def test_twenty_one_weeks_is_above_plan_maximum():
    # 21 > PLAN_MAX_WEEKS (20); start Planu najwcześniej race − (7·20 − 1) = as_of + (7·21 − 1) − 139 = as_of + 7.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(21), summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.weeks == 21
    assert result.reasons == [
        "Do startu zostało 21 pełnych Tygodni, a Plan trwa najwyżej 20 Tygodni. "
        f"Plan można rozpocząć najwcześniej {(DATA_CUTOFF + timedelta(days=7)).isoformat()}."
    ]
    assert result.proposals == []


def test_twenty_weeks_is_allowed():
    summary, metrics = gate_inputs()
    assert run_gate(NO, _goal(20), summary, metrics).status == GateStatus.OK


def test_marathon_in_eight_weeks_proposes_later_race_date():
    # MIN_WEEKS[M] = 14 > 8; propozycja: as_of + 7·14 − 1 = +97 dni.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(8, distance=Distance.M), summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons == ["Cel maraton wymaga co najmniej 14 Tygodni przygotowania (jest 8)."]
    assert len(result.proposals) == 1
    proposal = result.proposals[0]
    assert proposal.kind == "race_date"
    assert proposal.race_date == DATA_CUTOFF + timedelta(days=7 * MIN_WEEKS[Distance.M] - 1)
    assert proposal.race_date == DATA_CUTOFF + timedelta(days=97)


def test_eight_weeks_of_history_stops_with_history_reason():
    # Najstarszy bieg: dzień stanu − 56 + 1 = 55 dni wstecz < HISTORY_MIN_DAYS (91); aktywnych Tygodni 8 < 10.
    summary, metrics = gate_inputs(weeks_of_history=8)
    result = run_gate(NO, _goal(), summary, metrics)
    assert result.status == GateStatus.STOP
    assert len(result.reasons) == 1
    assert result.reasons[0].startswith("Historia treningowa jest poza zakresem systemu")
    assert "Historia obejmuje 55 dni" in result.reasons[0]
    assert result.proposals == []


def test_low_volume_warns():
    # 10 km/tydz. < MIN_WEEKLY_KM[10K] = 15.
    summary, metrics = gate_inputs(weekly_km=10.0)
    result = run_gate(NO, _goal(), summary, metrics)
    assert result.status == GateStatus.WARN
    assert result.reasons == []
    assert len(result.warnings) == 1
    assert "zalecane minimum" in result.warnings[0]


def test_realistic_target_is_ok():
    # 10 Tygodni, Prognoza 3000 s, cel 2950 s: r = 1 − 2950/3000 = 1,7% ≤ 0,25%·10 = 2,5%.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(10, 2950), summary, metrics)
    assert result.status == GateStatus.OK
    assert result.warnings == []


def test_ambitious_target_warns():
    # 10 Tygodni: OK do 2,5%, WARN do 5%. Cel 2880 s: r = 1 − 2880/3000 = 4%.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(10, 2880), summary, metrics)
    assert result.status == GateStatus.WARN
    assert result.reasons == []
    assert result.proposals == []
    assert len(result.warnings) == 1
    assert "jest ambitny" in result.warnings[0]


def test_unrealistic_target_stops_with_slower_target_proposal():
    # 10 Tygodni, cel 2800 s: r = 1 − 2800/3000 = 6,67% > 5%.
    # Realny czas: ceil(3000·(1 − 0,025)/10)·10 = ceil(292,5)·10 = 2930; wymagane Tygodnie 27 > 20, więc bez daty.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(10, 2800), summary, metrics)
    assert result.status == GateStatus.STOP
    assert any("jest nierealny" in r for r in result.reasons)
    assert [p.kind for p in result.proposals] == ["target_time"]
    assert result.proposals[0].target_time_s == 2930
    assert result.proposals[0].race_date is None


def test_unrealistic_target_in_eight_weeks_proposes_time_and_later_date():
    # 8 Tygodni, cel 2870 s: r = 1 − 2870/3000 = 4,33% > 0,5%·8 = 4%.
    # Czas: ceil(3000·(1 − 0,0025·8)/10)·10 = ceil(294)·10 = 2940.
    # Data: ceil(0,0433/0,0025) = ceil(17,3) = 18 Tygodni (8 < 18 ≤ 20): as_of + 7·18 − 1 = +125 dni.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(8, 2870), summary, metrics)
    assert result.status == GateStatus.STOP
    assert [p.kind for p in result.proposals] == ["target_time", "race_date"]
    assert result.proposals[0].target_time_s == 2940
    assert result.proposals[1].race_date == DATA_CUTOFF + timedelta(days=125)


def test_unrealistic_target_below_distance_minimum_dates_the_time_proposal():
    # 10K w 7 Tygodniach < MIN_WEEKS[10K] = 8, więc weeks_eff = 8 (≥ PLAN_MIN_WEEKS).
    # Cel 2800 s: r = 1 − 2800/3000 = 6,67% > 0,5%·8 = 4%.
    # Czas: ceil(3000·(1 − 0,0025·8)/10)·10 = ceil(294)·10 = 2940 s = 49:00.
    # Data: as_of + 7·8 − 1 = +55 dni; wymagane 27 Tygodni > 20, więc druga propozycja to data startu po 8 Tygodniach.
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(7, 2800), summary, metrics)
    assert result.status == GateStatus.STOP
    assert [p.kind for p in result.proposals] == ["target_time", "race_date"]
    race = DATA_CUTOFF + timedelta(days=55)
    target = result.proposals[0]
    assert target.target_time_s == 2940
    assert target.race_date == race
    assert target.text == f"Realny czas docelowy: 49:00 przy starcie nie wcześniej niż {race.isoformat()} (8 Tygodni)."
    assert result.proposals[1].race_date == race


def test_five_km_at_plan_minimum_is_not_stopped_on_weeks():
    # 6 = PLAN_MIN_WEEKS = MIN_WEEKS[5K]: żaden powód dotyczący liczby Tygodni (brak Prognozy 5K daje tylko ostrzeżenie).
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(6, distance=Distance.K5), summary, metrics)
    assert result.weeks == 6
    assert result.status != GateStatus.STOP
    assert result.reasons == []


@pytest.mark.parametrize(
    "goal",
    [
        _goal(5),
        _goal(1),
        _goal(8, distance=Distance.M),
        _goal(10, 2800),
        _goal(8, 2870),
        _goal(7, 2800),
    ],
    ids=["5-weeks", "1-week", "marathon-8-weeks", "target-too-fast", "target-and-date", "target-dated-7-weeks"],
)
def test_applying_proposals_passes_the_gate(goal):
    summary, metrics = gate_inputs()
    result = run_gate(NO, goal, summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.proposals
    after = run_gate(NO, _apply(goal, result), summary, metrics)
    assert after.status != GateStatus.STOP
