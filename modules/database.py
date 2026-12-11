"""Enkapsulasi koneksi dan operasi SQLite aplikasi Rencana Hari.

Seluruh SQL aplikasi berada di modul ini. Lapisan tampilan cukup
memanggil metode :class:`Database` dan menerima objek domain siap pakai.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

from modules.models import TIME_FORMAT, HealthRecord, Schedule

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "jadwal_harian.db"

CREATE_SCHEDULES_TABLE = """
CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    schedule_date TEXT NOT NULL,
    schedule_time TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    notes TEXT DEFAULT '',
    completed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""

CREATE_HEALTH_RECORDS_TABLE = """
CREATE TABLE IF NOT EXISTS health_records (
    record_date TEXT PRIMARY KEY,
    heart_rate INTEGER,
    weight REAL,
    sleep_hours REAL,
    steps INTEGER,
    water_glasses INTEGER,
    notes TEXT DEFAULT ''
)
"""

SELECT_SCHEDULE_COLUMNS = """
SELECT id, title, schedule_date, schedule_time,
       category, priority, notes, completed
FROM schedules
"""

SELECT_HEALTH_COLUMNS = """
SELECT record_date, heart_rate, weight, sleep_hours,
       steps, water_glasses, notes
FROM health_records
"""


class Database:
    """Satu pintu akses database agar UI tidak menulis SQL."""

    def __init__(self, path: Path | str = DEFAULT_DB_PATH) -> None:
        self.path = Path(path)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Buka koneksi sementara dan commit bila blok selesai normal."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row
            yield connection
            connection.commit()

    def initialize(self) -> None:
        """Buat berkas database dan tabel yang dibutuhkan bila belum ada."""
        with self.connect() as connection:
            connection.execute(CREATE_SCHEDULES_TABLE)
            connection.execute(CREATE_HEALTH_RECORDS_TABLE)

    def add_schedule(self, schedule: Schedule) -> int:
        """Simpan jadwal baru dan kembalikan id hasil insert."""
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO schedules
                    (title, schedule_date, schedule_time,
                     category, priority, notes, completed)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    schedule.title,
                    schedule.schedule_date.isoformat(),
                    schedule.schedule_time.strftime(TIME_FORMAT),
                    schedule.category,
                    schedule.priority,
                    schedule.notes,
                    int(schedule.completed),
                ),
            )
            return int(cursor.lastrowid or 0)

    def list_schedules(self, day: date) -> list[Schedule]:
        """Ambil seluruh jadwal satu tanggal, urut waktu."""
        with self.connect() as connection:
            rows = connection.execute(
                f"{SELECT_SCHEDULE_COLUMNS} WHERE schedule_date = ? "
                "ORDER BY schedule_time, id",
                (day.isoformat(),),
            ).fetchall()
        return [Schedule.from_row(row) for row in rows]

    def set_completed(self, schedule_id: int, completed: bool) -> None:
        """Ubah status selesai satu jadwal."""
        with self.connect() as connection:
            connection.execute(
                "UPDATE schedules SET completed = ? WHERE id = ?",
                (int(completed), schedule_id),
            )

    def delete_schedule(self, schedule_id: int) -> None:
        """Hapus satu jadwal berdasarkan id."""
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM schedules WHERE id = ?",
                (schedule_id,),
            )

    def get_health_record(self, day: date) -> HealthRecord | None:
        """Ambil catatan kesehatan satu tanggal, bila ada."""
        with self.connect() as connection:
            row = connection.execute(
                f"{SELECT_HEALTH_COLUMNS} WHERE record_date = ?",
                (day.isoformat(),),
            ).fetchone()
        return HealthRecord.from_row(row) if row is not None else None

    def list_health_records(self) -> list[HealthRecord]:
        """Ambil seluruh catatan kesehatan, terbaru lebih dahulu."""
        with self.connect() as connection:
            rows = connection.execute(
                f"{SELECT_HEALTH_COLUMNS} ORDER BY record_date DESC"
            ).fetchall()
        return [HealthRecord.from_row(row) for row in rows]

    def save_health_record(self, record: HealthRecord) -> None:
        """Simpan catatan kesehatan; tanggal yang sama akan diperbarui."""
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO health_records
                    (record_date, heart_rate, weight, sleep_hours,
                     steps, water_glasses, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(record_date) DO UPDATE SET
                    heart_rate = excluded.heart_rate,
                    weight = excluded.weight,
                    sleep_hours = excluded.sleep_hours,
                    steps = excluded.steps,
                    water_glasses = excluded.water_glasses,
                    notes = excluded.notes
                """,
                (
                    record.record_date.isoformat(),
                    record.heart_rate,
                    record.weight,
                    record.sleep_hours,
                    record.steps,
                    record.water_glasses,
                    record.notes,
                ),
            )