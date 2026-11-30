from datetime import timedelta

from llmrunplanner.domain import Distance, GateStatus, Goal
from llmrunplanner.safety import HEALTH_QUESTIONS, run_gate

from .builders import DATA_CUTOFF, default_threshold, gate_inputs

NO = {q.id: False for q in HEALTH_QUESTIONS}
REASONS = ["Próg z odcinków jednej Aktywności.", "D′ poniżej 100 m."]


def _goal(target_s: int, weeks: int = 10) -> Goal:
    return Goal(
        distance=Distance.K10, race_date=DATA_CUTOFF + timedelta(days=7 * weeks - 1), target_time_s=target_s
    )


def _uncertain_inputs():
    th = default_threshold().model_copy(update={"uncertain": True, "warnings": REASONS})
    return gate_inputs(threshold=th)


def test_certain_threshold_unrealistic_target_stops():
    # 2400 s przy prognozie 3000 s: wymagana poprawa 1 - 2400/3000 = 20%
    summary, metrics = gate_inputs()
    result = run_gate(NO, _goal(2400), summary, metrics)
    assert result.status == GateStatus.STOP
    assert any("jest nierealny" in r for r in result.reasons)
    assert any(p.kind == "target_time" for p in result.proposals)


def test_uncertain_threshold_unrealistic_target_warns_without_proposals():
    summary, metrics = _uncertain_inputs()
    result = run_gate(NO, _goal(2400), summary, metrics)
    assert result.status == GateStatus.WARN
    assert result.reasons == []
    assert result.proposals == []
    assert any("może być nierealny" in w for w in result.warnings)
    assert any("Prognoza pochodzi z Progu niepewnego" in w for w in result.warnings)
    uncertain = [w for w in result.warnings if w.startswith("Próg niepewny")]
    assert len(uncertain) == 1
    assert uncertain[0] == (
        "Próg niepewny: Próg z odcinków jednej Aktywności. D′ poniżej 100 m. "
        "Tempa Stref mogą być zbyt wolne, a Prognoza czasu zbyt pesymistyczna."
    )


def test_uncertain_threshold_realistic_target_gives_only_uncertain_warning():
    summary, metrics = _uncertain_inputs()
    result = run_gate(NO, _goal(2990), summary, metrics)
    assert result.status == GateStatus.WARN
    assert len(result.warnings) == 1
    assert result.warnings[0].startswith("Próg niepewny")
    assert result.proposals == []


def test_uncertain_threshold_does_not_hide_too_few_weeks():
    summary, metrics = _uncertain_inputs()
    result = run_gate(NO, _goal(2990, weeks=3), summary, metrics)
    assert result.status == GateStatus.STOP
    assert result.reasons
