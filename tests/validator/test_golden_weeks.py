import pytest

from llmrunplanner.domain import Distance, Phase

from .builders import week_ctx
from .golden import GOLDEN_RACE_WEEK, GOLDEN_RACE_WEEK_TARGET_KM, GOLDEN_WEEK, GOLDEN_WEEK_TARGET_KM


@pytest.mark.parametrize("distance", [Distance.K10, Distance.HM])
def test_golden_week_has_no_violations(rules, distance):
    ctx = week_ctx(GOLDEN_WEEK, target_km=GOLDEN_WEEK_TARGET_KM, distance=distance)
    assert rules.validate_week(ctx) == []


def test_golden_race_week_has_no_violations(rules):
    ctx = week_ctx(
        GOLDEN_RACE_WEEK,
        target_km=GOLDEN_RACE_WEEK_TARGET_KM,
        distance=Distance.K10,
        race_week=True,
        phase=Phase.TAPER,
    )
    assert ctx.is_race_week
    assert rules.validate_week(ctx) == []
