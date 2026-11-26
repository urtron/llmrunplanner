import pytest

from llmrunplanner.domain import Distance, Phase, RuleKind, WorkoutType, Zone

from .builders import week_ctx, workout

E, L, TM = WorkoutType.EASY, WorkoutType.LONG, WorkoutType.TEMPO
THR, VO2, REC = WorkoutType.THRESHOLD_INTERVALS, WorkoutType.VO2MAX_INTERVALS, WorkoutType.RECOVERY
Z1, Z2, Z3, Z4, Z5 = Zone.Z1, Zone.Z2, Zone.Z3, Zone.Z4, Zone.Z5
HARD, SOFT = RuleKind.HARD, RuleKind.SOFT

# Progi z rules.yaml, z których zbudowano ręcznie przypadki poniżej; test niżej pilnuje, by YAML się z nimi zgadzał.
ASSUMED_THRESHOLDS = {
    "T1": {"min_rest_days": 1},
    "T3": {"max_quality": 2, "max_long": 1},
    "T4": {"warn_below_pct": 80, "error_below_pct": 70},
    "T6": {"min_pct": -10, "max_pct": 5},
    "T7": {"min_days_before_race": 3},
}
ASSUMED_PER_DISTANCE = {
    "S7": {
        "max_km": {"5K": 16, "10K": 20, "HM": 24, "M": 35},
        "max_min": {"5K": 105, "10K": 120, "HM": 150, "M": 180},
    },
    "T5": {"max_long_share_pct": {"5K": 30, "10K": 35, "HM": 35, "M": 40}},
}

# Tempa reprezentatywne Stref przy progu 300 s/km: Z1 405, Z2 364,5, Z3 328,5, Z4 309, Z5 291 s/km.


def easy(day, km, type_=E, zone=Z2):
    return workout(day, type_, (1, [(zone, round(km * 1000))]))


def tempo(day):  # 1,5 + 3 + 1,5 = 6 km, jakościowa
    return workout(day, TM, (1, [(Z1, 1500)]), (1, [(Z3, 3000)]), (1, [(Z1, 1500)]))


def long_run(day, km, zone=Z2):
    return easy(day, km, L, zone)


def _w(workouts, target, **kw):
    return lambda: week_ctx(workouts, target_km=target, **kw)


def _share_week(low_km, high_zone, high_km):
    # Z2 w low_km oraz jeden TEMPO w high_zone; udział Z1–Z2 liczony z czasu (dystans × tempo Strefy)
    return [easy(1, low_km), workout(3, TM, (1, [(high_zone, round(high_km * 1000))]))]


BASE = [easy(1, 7), tempo(2), easy(4, 5.5), easy(5, 6), long_run(7, 10.5)]  # dni wolne 3 i 6, 35 km

# (id Reguły, nazwa przypadku, fabryka kontekstu, oczekiwany rodzaj Naruszenia albo None)
WEEK_CASES = [
    # S7: długie wybieganie w limicie dystansu i czasu (czas = 60 · limit_min / tempo Strefy)
    ("S7", "10k_ok_19_5_km", _w([long_run(7, 19.5)], 19.5), None),  # 19,5 · 364,5 s = 118,5 min < 120; limit czasu 19,75 km
    ("S7", "10k_time_limit_19_8_km", _w([long_run(7, 19.8)], 19.8), HARD),  # 19,8 · 364,5 s = 120,3 min > 120
    ("S7", "10k_slow_pace_time_limit", _w([long_run(7, 20, Z1)], 20), HARD),  # 20 km · 405 s = 135 min > 120
    ("S7", "5k_ok_exactly_16_km", _w([long_run(7, 16)], 16, distance=Distance.K5), None),  # limit 16 km; 16 · 364,5 s = 97 min < 105
    ("S7", "5k_distance_limit_16_1_km", _w([long_run(7, 16.1)], 16.1, distance=Distance.K5), HARD),
    ("S7", "hm_ok_exactly_24_km", _w([long_run(7, 24)], 24, distance=Distance.HM), None),  # 24 · 364,5 s = 145,8 min < 150
    ("S7", "hm_distance_limit_24_1_km", _w([long_run(7, 24.1)], 24.1, distance=Distance.HM), HARD),
    ("S7", "m_ok_29_5_km", _w([long_run(7, 29.5)], 29.5, distance=Distance.M), None),  # 29,5 · 364,5 s = 179,2 min; limit czasu 29,63 km
    ("S7", "m_time_limit_30_km", _w([long_run(7, 30)], 30, distance=Distance.M), HARD),  # 30 · 364,5 s = 182,3 min > 180
    ("S7", "easy_run_is_not_long", _w([easy(7, 30)], 30), None),
    # T1: co najmniej 1 dzień wolny; w Tygodniu startu liczą się dni 1–6
    ("T1", "ok_two_rest_days", _w(BASE, 35), None),
    ("T1", "ok_exactly_one_rest_day", _w([easy(d, 5) for d in (1, 2, 3, 4, 5, 7)], 30), None),  # wolny dzień 6
    ("T1", "no_rest_day", _w([easy(d, 5) for d in range(1, 8)], 35), HARD),
    ("T1", "race_week_rest_day_4_ok", _w([easy(d, 3) for d in (1, 2, 3, 5, 6)], 15, race_week=True), None),
    ("T1", "race_week_days_1_6_all_run", _w([easy(d, 3) for d in range(1, 7)], 18, race_week=True), HARD),  # dzień 7 to start
    ("T1", "same_days_not_race_week_ok", _w([easy(d, 3) for d in range(1, 7)], 18), None),  # wolny dzień 7
    # T2: żadne dwie Jednostki kluczowe dzień po dniu
    ("T2", "ok_gap_two_days", _w([tempo(2), long_run(4, 10)], 16), None),
    ("T2", "ok_easy_between", _w([tempo(2), easy(3, 5), long_run(4, 10)], 21), None),
    ("T2", "quality_then_long_adjacent", _w([easy(1, 5), tempo(2), long_run(3, 8)], 19), HARD),
    ("T2", "adjacent_listed_out_of_order", _w([long_run(3, 8), tempo(2)], 14), HARD),
    # T3: najwyżej 2 jakościowe i 1 długie
    ("T3", "ok_two_quality_one_long", _w([tempo(1), tempo(3), long_run(6, 10)], 22), None),  # granica: 2 i 1
    ("T3", "three_quality", _w([tempo(1), tempo(3), tempo(5)], 18), HARD),
    ("T3", "two_long_runs", _w([long_run(1, 8), long_run(4, 8)], 16), HARD),
    # T4: udział Z1–Z2 w czasie: poniżej 80% ostrzeżenie, poniżej 70% błąd
    ("T4", "ok_92_pct", _w(_share_week(10, Z4, 1), 11), None),  # 10 km Z2 = 3645 s; 1 km Z4 = 309 s; 3645/3954 = 92%
    (
        "T4",
        "ok_exactly_80_pct",
        _w(
            [
                easy(1, 7, REC, Z1),  # 7 km · 405 s = 2835 s
                easy(2, 2),  # 2 km · 364,5 s = 729 s
                workout(4, VO2, (1, [(Z4, 1000)]), (1, [(Z5, 2000)])),  # 309 s + 2 · 291 s = 891 s
            ],
            12,
        ),
        None,
    ),  # Z1–Z2: 3564 s z 4455 s = 80,0%
    ("T4", "warn_75_pct", _w(_share_week(10, Z4, 4), 14), SOFT),  # 3645 s z 3645 + 1236 = 4881 s = 74,7%
    (
        "T4",
        "warn_exactly_70_pct",
        _w(
            [
                easy(1, 9, REC, Z1),  # 9 km · 405 s = 3645 s
                easy(2, 4),  # 4 km · 364,5 s = 1458 s
                workout(4, TM, (1, [(Z3, 4000)])),  # 4 km · 328,5 s = 1314 s
                workout(6, VO2, (1, [(Z5, 3000)])),  # 3 km · 291 s = 873 s
            ],
            20,
        ),
        SOFT,
    ),  # Z1–Z2: 5103 s z 7290 s = 70,0%; próg błędu jest ostry
    ("T4", "error_60_pct", _w(_share_week(10, Z4, 8), 18), HARD),  # 3645 s z 3645 + 2472 = 6117 s = 59,6%
    ("T4", "empty_week_skipped", _w([], 35), None),
    # T5: długie wybieganie do 30% (5K), 35% (10K, HM), 40% (M) objętości 40 km
    ("T5", "10k_ok_exactly_35_pct", _w([easy(1, 12), easy(4, 14), long_run(7, 14)], 40), None),  # 14/40 = 35%
    ("T5", "10k_37_pct", _w([easy(1, 12), easy(4, 13), long_run(7, 15)], 40), SOFT),  # 15/40 = 37,5%
    ("T5", "5k_ok_exactly_30_pct", _w([easy(1, 14), easy(4, 14), long_run(7, 12)], 40, distance=Distance.K5), None),
    ("T5", "5k_32_pct", _w([easy(1, 13.5), easy(4, 13.5), long_run(7, 13)], 40, distance=Distance.K5), SOFT),  # 13/40 = 32,5%
    ("T5", "m_ok_exactly_40_pct", _w([easy(1, 12), easy(4, 12), long_run(7, 16)], 40, distance=Distance.M), None),
    ("T5", "m_42_pct", _w([easy(1, 11.5), easy(4, 11.5), long_run(7, 17)], 40, distance=Distance.M), SOFT),  # 17/40 = 42,5%
    ("T5", "no_long_run", _w([easy(1, 20), easy(4, 20)], 40), None),
    # T6: objętość od −10% do +5% celu 40 km, czyli 36,0–42,0 km
    ("T6", "ok_exact_target", _w([easy(1, 20), easy(4, 20)], 40), None),
    ("T6", "ok_exactly_minus_10_pct", _w([easy(1, 18), easy(4, 18)], 40), None),  # 36 km
    ("T6", "ok_exactly_plus_5_pct", _w([easy(1, 21), easy(4, 21)], 40), None),  # 42 km
    ("T6", "below_band", _w([easy(1, 18), easy(4, 17.9)], 40), HARD),  # 35,9 km = −10,25%
    ("T6", "above_band", _w([easy(1, 21), easy(4, 21.1)], 40), HARD),  # 42,1 km = +5,25%
    ("T6", "race_week_volume_without_start", _w([easy(1, 10), easy(3, 4)], 20, race_week=True, phase=Phase.TAPER), HARD),  # 14 km, start nie liczy się
    ("T6", "race_week_ok", _w([easy(1, 10), easy(3, 10)], 20, race_week=True, phase=Phase.TAPER), None),
    # T7: w Tygodniu startu nic w dniu 7, ostatnia Jednostka kluczowa najpóźniej w dniu 4
    ("T7", "race_week_key_on_day_4_ok", _w([tempo(2), easy(3, 5), tempo(4), easy(6, 3)], 20, race_week=True), None),
    ("T7", "race_week_no_key_ok", _w([easy(1, 5), easy(3, 5)], 10, race_week=True), None),
    ("T7", "not_race_week_key_on_day_6_ignored", _w([tempo(2), long_run(6, 10)], 16), None),
    ("T7", "race_week_key_on_day_5", _w([tempo(2), tempo(5)], 12, race_week=True), HARD),  # 7 − 5 = 2 dni < 3
    ("T7", "race_week_workout_on_race_day", _w([tempo(3), easy(7, 3)], 9, race_week=True), HARD),
]

_IDS = [f"{rid}-{name}" for rid, name, _, _ in WEEK_CASES]


@pytest.mark.parametrize(("rule_id", "name", "factory", "expected"), WEEK_CASES, ids=_IDS)
def test_week_rule(rules, rule_id, name, factory, expected):
    violations = rules.rule(rule_id).check(factory())
    assert [v.rule_id for v in violations] == [rule_id] * len(violations)
    assert [v.kind for v in violations] == ([] if expected is None else [expected])


@pytest.mark.parametrize("rule_id", sorted(ASSUMED_THRESHOLDS))
def test_cases_match_yaml_thresholds(rules, rule_id):
    thresholds = rules.spec(rule_id).thresholds
    for key, value in ASSUMED_THRESHOLDS[rule_id].items():
        assert thresholds[key] == value


@pytest.mark.parametrize("rule_id", sorted(ASSUMED_PER_DISTANCE))
def test_cases_match_yaml_per_distance_thresholds(rules, rule_id):
    thresholds = rules.spec(rule_id).thresholds
    for key, value in ASSUMED_PER_DISTANCE[rule_id].items():
        assert dict(thresholds[key]) == value


def test_t1_violation_names_days_and_location(rules):
    (v,) = rules.rule("T1").check(week_ctx([easy(d, 5) for d in range(1, 8)], target_km=35))
    assert v.location == "Tydzień 1"
    assert "Tydzień 1" in v.message
