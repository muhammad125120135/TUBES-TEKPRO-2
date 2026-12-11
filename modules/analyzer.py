"""Komputasi statistik dan analisis C4 berbasis NumPy dan SciPy.

Modul ini memisahkan seluruh perhitungan dari lapisan tampilan sehingga
rumus dapat diuji mandiri dan tidak tercampur dengan kode Streamlit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Sequence

import numpy as np
from scipy import stats

from modules.models import (
    OUTLIER_METRICS,
    TARGET_METRICS,
    HealthRecord,
    OutlierMetric,
    Schedule,
    TargetMetric,
)

HOURS_PER_DAY = 24
ACTIVE_START_HOUR = 6
ACTIVE_END_HOUR = 22
MIN_TARGET_SAMPLES = 3
MIN_OUTLIER_SAMPLES = 7
MIN_TREND_POINTS = 2
OUTLIER_Z_THRESHOLD = 2.0

SLEEP_TIP_THRESHOLD = 7.0
STEPS_TIP_THRESHOLD = 5000
WATER_TIP_THRESHOLD = 6


@dataclass(frozen=True)
class BusyHourReport:
    """Hasil analisis sebaran kegiatan per jam."""

    hour_counts: np.ndarray
    peak_count: int

    @property
    def peak_hours(self) -> tuple[int, ...]:
        """Jam-jam dengan jumlah kegiatan terbanyak."""
        return tuple(
            int(hour) for hour in np.flatnonzero(self.hour_counts == self.peak_count)
        )


@dataclass(frozen=True)
class FreeSlot:
    """Celah jam kosong pada rentang jam aktif."""

    start_hour: int
    length: int

    @property
    def end_hour(self) -> int:
        """Jam akhir celah (eksklusif)."""
        return self.start_hour + self.length


@dataclass(frozen=True)
class TargetChance:
    """Peluang mencapai target harian dari sebaran normal."""

    metric: TargetMetric
    target: float
    sample_count: int
    mean: float | None = None
    standard_deviation: float | None = None
    chance: float | None = None

    @property
    def has_result(self) -> bool:
        """True bila peluang berhasil dihitung."""
        return self.chance is not None

    @property
    def reason(self) -> str | None:
        """Alasan hasil kosong: ``insufficient``, ``constant``, atau None."""
        if self.chance is not None:
            return None
        if self.sample_count < MIN_TARGET_SAMPLES:
            return "insufficient"
        return "constant"


@dataclass(frozen=True)
class HealthTrend:
    """Deret waktu satu metrik kesehatan beserta targetnya."""

    metric: TargetMetric
    dates: np.ndarray
    values: np.ndarray
    target: float

    @property
    def has_series(self) -> bool:
        """True bila cukup titik untuk digambar sebagai garis."""
        return self.values.size >= MIN_TREND_POINTS


@dataclass(frozen=True)
class Anomaly:
    """Satu nilai kesehatan yang menyimpang jauh dari kebiasaan."""

    record_date: date
    metric: OutlierMetric
    value: float
    absolute_z: float


@dataclass(frozen=True)
class AnomalyReport:
    """Hasil deteksi hari tidak biasa untuk seluruh metrik."""

    anomalies: tuple[Anomaly, ...]
    checked_metrics: tuple[str, ...]


class ScheduleAnalyzer:
    """Komputasi NumPy untuk sebaran jadwal harian."""

    @staticmethod
    def busy_hours(schedules: Sequence[Schedule]) -> BusyHourReport:
        """Hitung histogram jumlah kegiatan tiap jam 00:00-23:00."""
        hours = np.fromiter(
            (schedule.schedule_time.hour for schedule in schedules),
            dtype=int,
            count=len(schedules),
        )
        counts, _ = np.histogram(hours, bins=np.arange(HOURS_PER_DAY + 1))
        return BusyHourReport(hour_counts=counts, peak_count=int(counts.max()))

    @staticmethod
    def longest_free_slot(report: BusyHourReport) -> FreeSlot | None:
        """Cari celah jam kosong terpanjang pada jam aktif."""
        free = report.hour_counts[ACTIVE_START_HOUR:ACTIVE_END_HOUR] == 0
        best_start = best_length = 0
        run_start = run_length = 0
        for offset, is_free in enumerate(free):
            if not is_free:
                run_length = 0
                continue
            if run_length == 0:
                run_start = offset
            run_length += 1
            if run_length > best_length:
                best_start, best_length = run_start, run_length
        if best_length == 0:
            return None
        return FreeSlot(ACTIVE_START_HOUR + best_start, best_length)


class HealthAnalyzer:
    """Komputasi statistik kesehatan berbasis NumPy dan SciPy."""

    @staticmethod
    def target_chance(
        records: Sequence[HealthRecord],
        metric: TargetMetric,
        target: float,
    ) -> TargetChance:
        """Perkirakan peluang nilai >= target memakai sebaran normal.

        Nilai peluang dihitung dengan ``scipy.stats.norm.sf`` sehingga
        setara dengan luas ekor kanan kurva normal di atas target.
        """
        samples = HealthAnalyzer._samples(records, metric.attribute)
        count = int(samples.size)
        if count < MIN_TARGET_SAMPLES:
            return TargetChance(metric, target, count)

        mean = float(samples.mean())
        deviation = float(samples.std(ddof=1))
        if deviation == 0:
            return TargetChance(metric, target, count, mean, deviation)

        chance = float(stats.norm.sf(target, loc=mean, scale=deviation))
        return TargetChance(metric, target, count, mean, deviation, chance)

    @staticmethod
    def trends(records: Sequence[HealthRecord]) -> list[HealthTrend]:
        """Susun deret waktu setiap metrik target, urut tanggal."""
        ordered = sorted(records, key=lambda record: record.record_date)
        trends = []
        for metric in TARGET_METRICS:
            points = [
                (record.record_date, float(value))
                for record in ordered
                if (value := record.value_of(metric.attribute)) is not None
            ]
            trends.append(
                HealthTrend(
                    metric=metric,
                    dates=np.array(
                        [day for day, _ in points], dtype="datetime64[D]"
                    ),
                    values=np.array([value for _, value in points], dtype=float),
                    target=metric.default,
                )
            )
        return trends

    @staticmethod
    def detect_anomalies(records: Sequence[HealthRecord]) -> AnomalyReport:
        """Tandai nilai dengan ``|z| >= 2`` sebagai hari tidak biasa.

        Setiap metrik membutuhkan minimal tujuh catatan agar z-score
        memiliki variasi yang cukup untuk dinilai.
        """
        ordered = sorted(records, key=lambda record: record.record_date)
        anomalies: list[Anomaly] = []
        checked: list[str] = []
        for metric in OUTLIER_METRICS:
            samples = [
                (record.record_date, float(value))
                for record in ordered
                if (value := record.value_of(metric.attribute)) is not None
            ]
            if len(samples) < MIN_OUTLIER_SAMPLES:
                continue
            checked.append(metric.label)
            values = np.array([value for _, value in samples], dtype=float)
            if float(values.std(ddof=1)) == 0:
                continue
            scores = np.abs(stats.zscore(values, ddof=1))
            for (record_date, value), score in zip(samples, scores):
                if score >= OUTLIER_Z_THRESHOLD:
                    anomalies.append(
                        Anomaly(
                            record_date=record_date,
                            metric=metric,
                            value=value,
                            absolute_z=float(score),
                        )
                    )
        anomalies.sort(key=lambda anomaly: anomaly.absolute_z, reverse=True)
        return AnomalyReport(tuple(anomalies), tuple(checked))

    @staticmethod
    def tips(record: HealthRecord | None) -> list[str]:
        """Susun tips umum dari catatan kesehatan hari terpilih."""
        if record is None:
            return [
                "Catat data secara konsisten agar Anda dapat melihat pola "
                "kebiasaan dari waktu ke waktu."
            ]

        tips = []
        if record.sleep_hours is not None and record.sleep_hours < SLEEP_TIP_THRESHOLD:
            tips.append(
                "Usahakan tidur 7–9 jam dan pertahankan jam tidur yang konsisten."
            )
        if record.steps is not None and record.steps < STEPS_TIP_THRESHOLD:
            tips.append(
                "Coba tambah gerak ringan, misalnya berjalan singkat atau "
                "peregangan di sela aktivitas."
            )
        if (
            record.water_glasses is not None
            and record.water_glasses < WATER_TIP_THRESHOLD
        ):
            tips.append(
                "Siapkan botol minum dan minum secara berkala sepanjang hari."
            )
        if record.heart_rate is not None:
            tips.append(
                "Ukur detak jantung saat kondisi dan waktu yang sama agar "
                "perbandingan antartanggal lebih konsisten."
            )
        if not tips:
            tips.append(
                "Catat data secara konsisten agar Anda dapat melihat pola "
                "kebiasaan dari waktu ke waktu."
            )
        return tips

    @staticmethod
    def _samples(
        records: Sequence[HealthRecord],
        attribute: str,
    ) -> np.ndarray:
        """Kumpulkan nilai tidak kosong untuk satu atribut kesehatan."""
        values = [
            float(value)
            for record in records
            if (value := record.value_of(attribute)) is not None
        ]
        return np.asarray(values, dtype=float)