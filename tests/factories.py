from datetime import UTC, date, datetime, time

from llmrunplanner.domain import CriticalSpeed, Threshold
from llmrunplanner.domain.activity import Activity, Athlete, Samples
from llmrunplanner.domain.enums import ActivitySource, HrSensor, Sex, SubSport

Piece = tuple[int, float, int | None]


def make_activity(
    day: date,
    *,
    id: str | None = None,
    athlete_id: str = "a1",
    start_hour: int = 8,
    duration_s: int = 3600,
    distance_m: float = 10000.0,
    sub_sport: SubSport = SubSport.STREET,
    has_hr: bool = True,
    has_gps: bool = True,
    hr_sensor: HrSensor | None = None,
) -> Activity:
    return Activity(
        id=id if id is not None else f"act-{day.isoformat()}-{start_hour}",
        athlete_id=athlete_id,
        source=ActivitySource.IMPORT,
        start_time=datetime.combine(day, time(start_hour), tzinfo=UTC),
        utc_offset_s=0,
        duration_s=duration_s,
        distance_m=distance_m,
        sub_sport=sub_sport,
        has_hr=has_hr,
        has_gps=has_gps,
        hr_sensor=hr_sensor,
    )


def make_samples(pieces: list[Piece], *, cadence: int | None = None) -> Samples:
    t_s, hr, speed, dist = [0], [pieces[0][2]], [pieces[0][1]], [0.0]
    for duration, v, h in pieces:
        for _ in range(duration):
            t_s.append(t_s[-1] + 1)
            hr.append(h)
            speed.append(v)
            dist.append(dist[-1] + v)
    n = len(t_s)
    return Samples(
        t_s=t_s,
        hr=hr,
        speed_mps=speed,
        distance_m=dist,
        altitude_m=[None] * n,
        cadence=[cadence] * n,
    )


def run(day: date, pieces: list[Piece], **activity_kwargs) -> tuple[Activity, Samples]:
    samples = make_samples(pieces)
    activity = make_activity(
        day,
        duration_s=sum(p[0] for p in pieces),
        distance_m=samples.distance_m[-1],
        **activity_kwargs,
    )
    return activity, samples


def make_athlete(
    *,
    sex: Sex = Sex.M,
    birth_year: int = 1990,
    hr_max_override: int | None = None,
    hr_rest_override: int | None = None,
) -> Athlete:
    return Athlete(
        id="a1",
        label="test",
        source=ActivitySource.IMPORT,
        sex=sex,
        birth_year=birth_year,
        hr_max_override=hr_max_override,
        hr_rest_override=hr_rest_override,
    )


def make_threshold(
    *,
    hr_bpm: int | None = 180,
    pace_s_per_km: float | None = 300.0,
    uncertain: bool = False,
    warnings: list[str] | None = None,
    hr_issues: list[str] | None = None,
) -> Threshold:
    cs = CriticalSpeed(
        cv_mps=None if pace_s_per_km is None else 1000 / pace_s_per_km,
        d_prime_m=200,
        r2=1.0,
        efforts=[],
        valid=pace_s_per_km is not None,
        issues=[],
    )
    return Threshold(
        critical_speed=cs,
        pace_s_per_km=pace_s_per_km,
        hr_bpm=hr_bpm,
        hr_issues=hr_issues or [],
        window_days=182,
        uncertain=uncertain,
        warnings=warnings or [],
    )
