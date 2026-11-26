from llmrunplanner.domain import WorkoutType, Zone

from .builders import workout

GOLDEN_WEEK_TARGET_KM = 40.0
GOLDEN_RACE_WEEK_TARGET_KM = 20.0

# Tydzień BUILD, dni wolne 3 i 6; Jednostki kluczowe w dniach 2 i 7 (nie sąsiadują).
# Dystanse: 8 + 9,6 + 6,4 + 3 + 13 = 40,0 km (cel 40 km, środek pasma T6).
# Czas przy tempach Stref (progowe 300 s/km): Z2 31,4 km × 364,5 s = 11 445 s; Z1 4,6 km × 405 s = 1 863 s;
# Z4 4 km × 309 s = 1 236 s; razem 14 544 s, z czego Z1–Z2 13 308 s = 91,5% (T4: co najmniej 80%).
# Długie wybieganie 13 km = 32,5% objętości (T5: do 35%), 79 min (S7: do 120 min / 20 km dla 10K, 150 min / 24 km dla HM).
GOLDEN_WEEK = [
    workout(1, WorkoutType.EASY, (1, [(Zone.Z2, 8000)])),  # 8 km
    workout(
        2,
        WorkoutType.THRESHOLD_INTERVALS,
        (1, [(Zone.Z2, 2000)]),
        (4, [(Zone.Z4, 1000), (Zone.Z1, 400)]),
        (1, [(Zone.Z2, 2000)]),
    ),  # 2 + 4 × 1,4 + 2 = 9,6 km
    workout(4, WorkoutType.EASY, (1, [(Zone.Z2, 6400)])),  # 6,4 km
    workout(5, WorkoutType.RECOVERY, (1, [(Zone.Z1, 3000)])),  # 3 km
    workout(7, WorkoutType.LONG, (1, [(Zone.Z2, 13000)])),  # 13 km
]

# Tydzień startu (TAPER, start w dniu 7, którego nie zajmuje żadna Jednostka); dni wolne 3 i 5.
# Ostatnia Jednostka kluczowa w dniu 4, czyli 3 dni przed startem (T7).
# Dystanse: 5 + 4,8 + 7,2 + 3 = 20,0 km (cel 20 km).
# Czas: Z2 15,8 km × 364,5 s = 5 759 s; Z1 1,2 km × 405 s = 486 s; Z4 3 km × 309 s = 927 s; razem 7 172 s,
# z czego Z1–Z2 6 245 s = 87,1%.
GOLDEN_RACE_WEEK = [
    workout(1, WorkoutType.EASY, (1, [(Zone.Z2, 5000)])),  # 5 km
    workout(2, WorkoutType.EASY, (1, [(Zone.Z2, 4800)])),  # 4,8 km
    workout(
        4,
        WorkoutType.THRESHOLD_INTERVALS,
        (1, [(Zone.Z2, 1500)]),
        (3, [(Zone.Z4, 1000), (Zone.Z1, 400)]),
        (1, [(Zone.Z2, 1500)]),
    ),  # 1,5 + 3 × 1,4 + 1,5 = 7,2 km
    workout(6, WorkoutType.EASY, (1, [(Zone.Z2, 3000)])),  # 3 km
]
