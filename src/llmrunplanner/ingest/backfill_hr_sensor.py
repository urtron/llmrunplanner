import sqlite3
from collections import Counter
from pathlib import Path

from garmin_fit_sdk import Decoder, Stream

from ..config import load_settings
from ..storage.sqlite import connect, set_activity_hr_sensor
from .fit import hr_sensor_from_messages


def _decode_messages(path: Path) -> dict:
    messages, errors = Decoder(Stream.from_byte_array(bytearray(path.read_bytes()))).read()
    if errors:
        raise ValueError(f"Błędy dekodowania pliku FIT: {errors}")
    return messages


def backfill_hr_sensor(conn: sqlite3.Connection, fit_dir: Path) -> tuple[int, int]:
    """Uzupełnia rodzaj czujnika tętna w Aktywnościach z Garmina; zwraca (uzupełnione, brak pliku lub błąd)."""
    rows = conn.execute(
        "SELECT id, garmin_activity_id FROM activity "
        "WHERE garmin_activity_id IS NOT NULL AND hr_sensor IS NULL AND has_hr = 1"
    ).fetchall()
    updated = missing = 0
    for activity_id, garmin_id in rows:
        path = fit_dir / f"{garmin_id}.fit"
        try:
            messages = _decode_messages(path)
        except Exception:
            missing += 1
            continue
        set_activity_hr_sensor(conn, activity_id, hr_sensor_from_messages(messages, True))
        updated += 1
    return updated, missing


def main() -> None:
    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        updated, missing = backfill_hr_sensor(conn, settings.fit_dir)
        totals = Counter(r[0] for r in conn.execute("SELECT hr_sensor FROM activity"))
    finally:
        conn.close()
    print(f"Uzupełniono: {updated}, brak pliku lub błąd: {missing}")
    for sensor, count in sorted(totals.items(), key=lambda kv: str(kv[0])):
        print(f"{sensor or 'brak'}: {count}")


if __name__ == "__main__":
    main()
