import pytest

from llmrunplanner.domain import Distance, Phase, RuleKind

from .builders import skeleton_ctx

B, U, K, T = Phase.BASE, Phase.BUILD, Phase.PEAK, Phase.TAPER
HARD, SOFT = RuleKind.HARD, RuleKind.SOFT

# Progi z rules.yaml, z których zbudowano ręcznie przypadki poniżej; test niżej pilnuje, by YAML się z nimi zgadzał.
ASSUMED_THRESHOLDS = {
    "S1b": {"min_phase_weeks": 2},
    "S2": {"min_reduction_pct": 40, "max_reduction_pct": 60},
    "S3": {"warn_above_pct": 110, "error_above_pct": 120},
    "S4": {"warn_above_pct": 10, "error_above_pct": 20, "deload_min_drop_pct": 15},
    "S6": {"build_weeks_max": 4, "deload_min_drop_pct": 15},
}
ASSUMED_TAPER_WEEKS = {"5K": [1, 1], "10K": [1, 1], "HM": [1, 2], "M": [2, 3]}


def _sk(vols, phases, **kw):
    return lambda: skeleton_ctx(vols, phases, **kw)


# (id Reguły, nazwa przypadku, fabryka kontekstu, oczekiwany rodzaj Naruszenia albo None)
SKELETON_CASES = [
    # S1: kolejność Faz niemalejąca, ostatnia Faza to TAPER
    ("S1", "ok", _sk([30, 32, 34, 17], [B, U, K, T]), None),
    ("S1", "ok_starts_from_build", _sk([30, 32, 17], [U, U, T]), None),
    ("S1", "decreasing_order", _sk([30, 32, 34, 17], [B, K, U, T]), HARD),  # Tydzień 3 (BUILD) po PEAK
    ("S1", "last_week_not_taper", _sk([30, 32, 34], [B, U, K]), HARD),
    # S1b: Faza inna niż TAPER co najmniej 2 Tygodnie (próg wprost: 2 Tygodnie są dozwolone)
    ("S1b", "ok_two_weeks_each", _sk([30, 31, 33, 34, 17], [B, B, U, U, T]), None),
    ("S1b", "ok_one_week_taper", _sk([30, 31, 17], [B, B, T]), None),
    ("S1b", "one_week_base", _sk([30, 32, 34, 17], [B, U, U, T]), SOFT),
    # S2, 10K: taper 1 Tydzień, średnia objętości tapera 40–60% szczytu (szczyt 40 km: 16–24 km)
    ("S2", "ok_50_pct", _sk([30, 40, 20], [B, U, T]), None),
    ("S2", "ok_exactly_60_pct", _sk([30, 40, 24], [B, U, T]), None),  # 24/40 = 60%
    ("S2", "ok_exactly_40_pct", _sk([30, 40, 16], [B, U, T]), None),  # 16/40 = 40%
    ("S2", "too_shallow_75_pct", _sk([30, 40, 30], [B, U, T]), HARD),  # 30/40 = 75%
    ("S2", "too_deep_25_pct", _sk([30, 40, 10], [B, U, T]), HARD),  # 10/40 = 25%
    ("S2", "10k_two_week_taper", _sk([30, 40, 20, 20], [B, U, T, T]), HARD),  # 2 Tygodnie przy limicie 1; średnia 50%
    ("S2", "no_taper", _sk([30, 40], [B, U]), HARD),
    ("S2", "only_taper_weeks_no_build", _sk([20, 20], [T, T], distance=Distance.M), HARD),  # długość 2 zgodna z M; brak budowy
    # S2, HM: 1–2 Tygodnie; maraton: 2–3 Tygodnie
    ("S2", "hm_two_week_taper_ok", _sk([30, 40, 24, 16], [B, U, T, T], distance=Distance.HM), None),  # średnia 20 = 50%
    ("S2", "hm_three_week_taper", _sk([30, 40, 24, 20, 16], [B, U, T, T, T], distance=Distance.HM), HARD),
    ("S2", "m_three_week_taper_ok", _sk([60, 60, 36, 30, 24], [U, K, T, T, T], distance=Distance.M), None),  # średnia 30 = 50%
    ("S2", "m_one_week_taper", _sk([60, 60, 30], [U, K, T], distance=Distance.M), HARD),
    # S3: Tydzień 1 wobec średniej z 4 Tygodni (30 km): 110% = 33 km, 120% = 36 km
    ("S3", "ok_below_warn_100_pct", _sk([30, 20], [B, T]), None),
    ("S3", "ok_exactly_110_pct", _sk([33, 20], [B, T]), None),  # 33/30 = 110%
    ("S3", "warn_115_pct", _sk([34.5, 20], [B, T]), SOFT),  # 34,5/30 = 115%
    ("S3", "warn_exactly_120_pct", _sk([36, 20], [B, T]), SOFT),  # 36/30 = 120%, próg błędu jest ostry
    ("S3", "error_127_pct", _sk([38, 20], [B, T]), HARD),  # 38/30 = 126,7%
    ("S3", "zero_baseline_skipped", _sk([43, 20], [B, T], avg_weekly_km_last_4w=0.0), None),
    # S4: przyrost wobec poprzedniego Tygodnia: do 10% bez uwag, do 20% ostrzeżenie, powyżej 20% błąd
    ("S4", "ok_below_warn_3_pct", _sk([30, 31, 15], [B, B, T]), None),  # +3,3%
    ("S4", "ok_exactly_10_pct", _sk([30, 33, 15], [B, B, T]), None),  # 33/30 = +10%
    ("S4", "warn_13_pct", _sk([30, 34, 15], [B, B, T]), SOFT),  # +13,3%
    ("S4", "warn_exactly_20_pct", _sk([30, 36, 15], [B, B, T]), SOFT),  # 36/30 = +20%
    ("S4", "error_23_pct", _sk([30, 37, 15], [B, B, T]), HARD),  # +23,3%
    # po Tygodniu odciążającym (≥15% niższym) odniesieniem jest Tydzień sprzed odciążenia (40 km)
    ("S4", "after_deload_back_to_100_pct", _sk([40, 32, 40, 20], [B, B, B, T]), None),  # 32 ≤ 34: odciążenie; 40/40
    ("S4", "after_deload_warn_112_pct", _sk([40, 32, 44.8, 20], [B, B, B, T]), SOFT),  # 44,8/40 = +12%
    ("S4", "after_deload_error_125_pct", _sk([40, 32, 50, 20], [B, B, B, T]), HARD),  # 50/40 = +25%
    ("S4", "two_deloads_ref_first_week", _sk([40, 32, 25, 50, 20], [B, B, B, B, T]), HARD),  # 32, 25 odciążenia; 50/40 = +25%
    # S6: najwyżej 4 Tygodnie budowania z rzędu (poza taperem)
    ("S6", "ok_four_builds", _sk([30, 31, 32, 33, 17], [B, B, B, U, T]), None),
    ("S6", "ok_deload_after_four", _sk([30, 32, 34, 36, 28, 34, 17], [B, B, B, U, U, U, T]), None),  # 28 ≤ 30,6: odciążenie
    ("S6", "ok_exactly_15_pct_drop_is_deload", _sk([30, 31, 32, 40, 34, 17], [B, B, B, U, U, T]), None),  # 34 = 0,85 · 40
    ("S6", "five_builds", _sk([30, 31, 32, 33, 34, 17], [B, B, B, U, U, T]), SOFT),
    ("S6", "drop_just_under_15_pct_not_deload", _sk([30, 31, 32, 40, 34.1, 17], [B, B, B, U, U, T]), SOFT),  # 34,1 > 34
]

_IDS = [f"{rid}-{name}" for rid, name, _, _ in SKELETON_CASES]


@pytest.mark.parametrize(("rule_id", "name", "factory", "expected"), SKELETON_CASES, ids=_IDS)
def test_skeleton_rule(rules, rule_id, name, factory, expected):
    violations = rules.rule(rule_id).check(factory())
    assert [v.rule_id for v in violations] == [rule_id] * len(violations)
    assert [v.kind for v in violations] == ([] if expected is None else [expected])


@pytest.mark.parametrize("rule_id", sorted(ASSUMED_THRESHOLDS))
def test_cases_match_yaml_thresholds(rules, rule_id):
    thresholds = rules.spec(rule_id).thresholds
    for key, value in ASSUMED_THRESHOLDS[rule_id].items():
        assert thresholds[key] == value


def test_taper_weeks_match_yaml(rules):
    assert {k: list(v) for k, v in rules.spec("S2").thresholds["taper_weeks"].items()} == ASSUMED_TAPER_WEEKS


def test_violation_messages_are_polish_and_located(rules):
    (v,) = rules.rule("S3").check(skeleton_ctx([38, 20], [B, T]))
    assert v.location == "Tydzień 1"
    assert "średniej" in v.message and v.message_for_model
