from ..safety.builders import default_threshold, gate_inputs


def test_uncertain_threshold_reaches_summary():
    reasons = ["Próg z odcinków jednej Aktywności."]
    th = default_threshold().model_copy(update={"uncertain": True, "warnings": reasons})
    summary, _ = gate_inputs(threshold=th)
    assert summary.threshold_uncertain is True
    assert summary.threshold_warnings == reasons


def test_certain_threshold_reaches_summary():
    summary, _ = gate_inputs()
    assert summary.threshold_uncertain is False
    assert summary.threshold_warnings == []
