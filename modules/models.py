"""Model domain aplikasi Rencana Hari.

Modul ini hanya memuat struktur data, aturan validasi, dan perilaku
turunan entitas. Tidak ada akses database, Streamlit, maupun Matplotlib
di sini agar model tetap murni dan mudah diuji.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any, ClassVar, Mapping, Sequence

CATEGORIES: tuple[str, ...] = (
    "Pribadi",
    "Kerja / Kuliah",
    "Kesehatan",
    "Keluarga",
    "Keuangan",
    "Lainnya",
)
PRIORITIES: tuple[str, ...] = ("Rendah", "Sedang", "Tinggi")
DEFAULT_PRIORITY = "Sedang"
HIGH_PRIORITY = "Tinggi"
TIME_FORMAT = "%H:%M"


class ValidationError(ValueError):
    """Dilempar saat data masukan melanggar aturan domain."""


@dataclass(frozen=True)
class DomainModel(ABC):
    """Kelas dasar seluruh entitas domain.

    Subclass wajib mengimplementasikan :meth:`validate`. Metode tersebut
    dipanggil otomatis melalui ``__post_init__`` sehingga objek tidak
    pernah berada dalam keadaan tidak valid.
    """

    def __post_init__(self) -> None:
        """Validasi objek segera setelah dibuat."""
        self.validate()

    @abstractmethod
    def validate(self) -> None:
        """Periksa seluruh aturan domain entitas ini."""


@dataclass(frozen=True)
class Schedule(DomainModel):
    """Satu kegiatan pada tanggal dan jam tertentu."""

    title: str
    schedule_date: date
    schedule_time: time
    category: str = CATEGORIES[0]
    priority: str = DEFAULT_PRIORITY
    notes: str = ""
    completed: bool = False
    id: int | None = None

    def __post_init__(self) -> None:
        """Rapikan teks masukan sebelum divalidasi."""
        object.__setattr__(self, "title", self.title.strip())
        object.__setattr__(self, "notes", self.notes.strip())
        super().__post_init__()

    def validate(self) -> None:
        """Pastikan judul, tanggal, waktu, kategori, dan prioritas sah."""
        if not self.title:
            raise ValidationError("Kegiatan wajib diisi.")
        if not isinstance(self.schedule_date, date):
            raise ValidationError("Tanggal jadwal tidak valid.")
        if not isinstance(self.schedule_time, time):
            raise ValidationError("Waktu jadwal tidak valid.")
        if self.category not in CATEGORIES:
            raise ValidationError(f"Kategori tidak dikenal: {self.category}.")
        if self.priority not in PRIORITIES:
            raise ValidationError(f"Prioritas tidak dikenal: {self.priority}.")

    def scheduled_at(self) -> datetime:
        """Gabungkan tanggal dan jam menjadi satu datetime."""
        return datetime.combine(self.schedule_date, self.schedule_time)

    def is_overdue(self, now: datetime | None = None) -> bool:
        """True bila kegiatan belum selesai dan waktunya sudah lewat."""
        return not self.completed and self.scheduled_at() < (now or datetime.now())

    def status_label(self, now: datetime | None = None) -> str:
        """Label status siap tampil pada agenda."""
        if self.completed:
            return "Selesai"
        return "Terlewat" if self.is_overdue(now) else "Belum selesai"

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Schedule":
        """Bangun objek dari satu baris tabel ``schedules``."""
        return cls(
            id=int(row["id"]),
            title=str(row["title"]),
            schedule_date=date.fromisoformat(str(row["schedule_date"])),
            schedule_time=time.fromisoformat(str(row["schedule_time"])),
            category=str(row["category"]),
            priority=str(row["priority"]),
            notes=str(row["notes"] or ""),
            completed=bool(row["completed"]),
        )


@dataclass(frozen=True)
class ScheduleSummary:
    """Ringkasan agenda untuk satu tanggal."""

    total: int
    completed: int
    high_priority_pending: int
    overdue: int

    @property
    def remaining(self) -> int:
        """Jumlah kegiatan yang belum selesai."""
        return self.total - self.completed

    @classmethod
    def from_schedules(
        cls,
        schedules: Sequence[Schedule],
        now: datetime | None = None,
    ) -> "ScheduleSummary":
        """Hitung ringkasan langsung dari daftar jadwal."""
        moment = now or datetime.now()
        return cls(
            total=len(schedules),
            completed=sum(schedule.completed for schedule in schedules),
            high_priority_pending=sum(
                schedule.priority == HIGH_PRIORITY and not schedule.completed
                for schedule in schedules
            ),
            overdue=sum(schedule.is_overdue(moment) for schedule in schedules),
        )


@dataclass(frozen=True)
class HealthRecord(DomainModel):
    """Catatan kesehatan manual untuk satu tanggal."""

    LABELS: ClassVar[dict[str, str]] = {
        "heart_rate": "Detak jantung (BPM)",
        "weight": "Berat badan (kg)",
        "sleep_hours": "Durasi tidur (jam)",
        "steps": "Jumlah langkah",
        "water_glasses": "Air minum (gelas)",
    }
    LIMITS: ClassVar[dict[str, tuple[float, float]]] = {
        "heart_rate": (1, 400),
        "weight": (0.1, 1000.0),
        "sleep_hours": (0.0, 24.0),
        "steps": (0, 200_000),
        "water_glasses": (0, 100),
    }

    record_date: date
    heart_rate: int | None = None
    weight: float | None = None
    sleep_hours: float | None = None
    steps: int | None = None
    water_glasses: int | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        """Rapikan catatan sebelum divalidasi."""
        object.__setattr__(self, "notes", self.notes.strip())
        super().__post_init__()

    def validate(self) -> None:
        """Periksa rentang tiap pengukuran dan isi catatan."""
        if not isinstance(self.record_date, date):
            raise ValidationError("Tanggal catatan kesehatan tidak valid.")
        for attribute, (low, high) in self.LIMITS.items():
            value = getattr(self, attribute)
            if value is None:
                continue
            if not low <= value <= high:
                raise ValidationError(
                    f"{self.LABELS[attribute]} harus antara {low:g} dan {high:g}."
                )
        if not self.has_measurements and not self.notes:
            raise ValidationError(
                "Isi setidaknya satu pengukuran atau catatan kesehatan."
            )

    @property
    def measurements(self) -> tuple[int | float | None, ...]:
        """Seluruh nilai pengukuran dalam urutan kolom database."""
        return (
            self.heart_rate,
            self.weight,
            self.sleep_hours,
            self.steps,
            self.water_glasses,
        )

    @property
    def has_measurements(self) -> bool:
        """True bila sedikitnya satu pengukuran terisi."""
        return any(value is not None for value in self.measurements)

    def value_of(self, attribute: str) -> int | float | None:
        """Ambil satu pengukuran berdasarkan nama atributnya."""
        return getattr(self, attribute)

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "HealthRecord":
        """Bangun objek dari satu baris tabel ``health_records``."""
        return cls(
            record_date=date.fromisoformat(str(row["record_date"])),
            heart_rate=row["heart_rate"],
            weight=row["weight"],
            sleep_hours=row["sleep_hours"],
            steps=row["steps"],
            water_glasses=row["water_glasses"],
            notes=str(row["notes"] or ""),
        )


@dataclass(frozen=True)
class TargetMetric:
    """Metrik kesehatan yang memiliki target harian."""

    label: str
    attribute: str
    unit: str
    default: float
    step: float


TARGET_METRICS: tuple[TargetMetric, ...] = (
    TargetMetric("Jumlah langkah", "steps", "langkah", 8000.0, 500.0),
    TargetMetric("Durasi tidur", "sleep_hours", "jam", 7.0, 0.5),
    TargetMetric("Air minum", "water_glasses", "gelas", 8.0, 1.0),
)

TARGET_METRICS_BY_LABEL: dict[str, TargetMetric] = {
    metric.label: metric for metric in TARGET_METRICS
}


@dataclass(frozen=True)
class OutlierMetric:
    """Metrik yang diperiksa pada deteksi hari tidak biasa."""

    label: str
    attribute: str


OUTLIER_METRICS: tuple[OutlierMetric, ...] = (
    OutlierMetric("Detak jantung (BPM)", "heart_rate"),
    OutlierMetric("Berat (kg)", "weight"),
    OutlierMetric("Tidur (jam)", "sleep_hours"),
    OutlierMetric("Langkah", "steps"),
    OutlierMetric("Air (gelas)", "water_glasses"),
)