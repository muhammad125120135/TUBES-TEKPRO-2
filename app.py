"""Antarmuka Streamlit aplikasi Rencana Hari.

Berkas ini hanya mengatur tampilan dan orkestrasi. Seluruh SQL berada
di :mod:`modules.database`, perhitungan di :mod:`modules.analyzer`, dan
pembuatan grafik di :mod:`modules.visualizer`.
"""

from __future__ import annotations

from datetime import date, time

import pandas as pd
import streamlit as st

from modules.analyzer import (
    ACTIVE_END_HOUR,
    ACTIVE_START_HOUR,
    MIN_OUTLIER_SAMPLES,
    MIN_TARGET_SAMPLES,
    AnomalyReport,
    HealthAnalyzer,
    ScheduleAnalyzer,
)
from modules.database import DEFAULT_DB_PATH, Database
from modules.models import (
    CATEGORIES,
    PRIORITIES,
    TARGET_METRICS,
    TARGET_METRICS_BY_LABEL,
    HealthRecord,
    Schedule,
    ScheduleSummary,
    ValidationError,
)
from modules.visualizer import plot_busy_hours, plot_health_trends

PRIORITY_ICONS = {
    "Tinggi": ":material/priority_high:",
    "Sedang": ":material/remove:",
    "Rendah": ":material/keyboard_arrow_down:",
}
STATUS_ICONS = {
    "done": ":material/check_circle:",
    "overdue": ":material/warning:",
    "pending": ":material/radio_button_unchecked:",
}


@st.cache_resource
def get_database() -> Database:
    """Buka dan siapkan database sekali per proses Streamlit."""
    database = Database(DEFAULT_DB_PATH)
    database.initialize()
    return database


def render_sidebar() -> date:
    """Tampilkan panel samping dan kembalikan tanggal terpilih."""
    with st.sidebar:
        st.title("Rencana Hari")
        st.caption("Atur waktu agar hari Anda lebih terarah.")
        selected_date = st.date_input(
            "Pilih tanggal",
            value=date.today(),
            key="selected_date",
        )
        st.divider()
        st.subheader("Tentang aplikasi")
        st.caption(
            "Data jadwal tersimpan secara lokal di database SQLite "
            "(`data/jadwal_harian.db`)."
        )
    return selected_date


def render_summary(summary: ScheduleSummary) -> None:
    """Tampilkan lima metrik ringkasan agenda."""
    total, done, remaining, overdue, high_priority = st.columns(5)
    total.metric("Total kegiatan", summary.total, border=True)
    done.metric("Sudah selesai", summary.completed, border=True)
    remaining.metric("Belum selesai", summary.remaining, border=True)
    overdue.metric("Terlewat", summary.overdue, border=True)
    high_priority.metric("Prioritas tinggi", summary.high_priority_pending, border=True)


def render_schedule_form(database: Database, selected_date: date) -> None:
    """Tampilkan formulir penambahan jadwal beserta penyimpanannya."""
    saved = st.session_state.pop("schedule_saved", False)
    with st.container(border=True):
        st.subheader("Tambah jadwal")
        with st.form("add_schedule", clear_on_submit=True, border=False):
            title = st.text_input("Kegiatan", placeholder="Contoh: Olahraga pagi")
            schedule_time = st.time_input("Waktu", value=time(7, 0))
            category = st.selectbox("Kategori", CATEGORIES)
            priority = st.segmented_control("Prioritas", PRIORITIES, default="Sedang")
            notes = st.text_area("Catatan", placeholder="Opsional", height=100)
            submitted = st.form_submit_button(
                "Simpan jadwal",
                icon=":material/add_circle:",
                type="primary",
                width="stretch",
            )

        if submitted:
            try:
                schedule = Schedule(
                    title=title,
                    schedule_date=selected_date,
                    schedule_time=schedule_time,
                    category=category,
                    priority=priority or "Sedang",
                    notes=notes,
                )
            except ValidationError as error:
                st.error(str(error))
            else:
                database.add_schedule(schedule)
                st.session_state["schedule_saved"] = True
                st.rerun()

    if saved:
        st.success("Jadwal berhasil disimpan.")


def render_agenda(database: Database, schedules: list[Schedule]) -> None:
    """Tampilkan kartu agenda hari terpilih."""
    with st.container(border=True):
        st.subheader("Agenda hari ini")
        if not schedules:
            st.info(
                "Belum ada kegiatan untuk tanggal ini. "
                "Tambahkan jadwal dari formulir di sebelah kiri.",
                icon=":material/event_available:",
            )
            return
        for schedule in schedules:
            render_schedule_item(database, schedule)


def render_schedule_item(database: Database, schedule: Schedule) -> None:
    """Tampilkan satu kegiatan pada agenda."""
    if schedule.completed:
        status_icon = STATUS_ICONS["done"]
    elif schedule.is_overdue():
        status_icon = STATUS_ICONS["overdue"]
    else:
        status_icon = STATUS_ICONS["pending"]

    with st.container(border=True):
        info_column, action_column = st.columns([5, 1], vertical_alignment="center")
        with info_column:
            title = (
                f"~~{schedule.title}~~" if schedule.completed else schedule.title
            )
            st.markdown(
                f"#### {status_icon} {schedule.schedule_time:%H:%M} — {title}"
            )
            st.caption(
                f"{PRIORITY_ICONS[schedule.priority]} {schedule.priority} · "
                f":material/label: {schedule.category} · {schedule.status_label()}"
            )
            if schedule.notes:
                st.write(schedule.notes)
        with action_column:
            render_schedule_actions(database, schedule)


def render_schedule_actions(database: Database, schedule: Schedule) -> None:
    """Tampilkan tombol selesai/batal dan hapus untuk satu kegiatan."""
    if schedule.id is None:
        return
    if schedule.completed:
        if st.button(
            "Batal",
            key=f"undo_{schedule.id}",
            icon=":material/undo:",
            width="stretch",
        ):
            database.set_completed(schedule.id, False)
            st.rerun()
    elif st.button(
        "Selesai",
        key=f"complete_{schedule.id}",
        icon=":material/check:",
        width="stretch",
    ):
        database.set_completed(schedule.id, True)
        st.rerun()

    if st.button(
        "Hapus",
        key=f"delete_{schedule.id}",
        icon=":material/delete:",
        width="stretch",
    ):
        database.delete_schedule(schedule.id)
        st.rerun()


def format_peak_hours(hours: tuple[int, ...]) -> str:
    """Rangkum jam tersibuk menjadi teks pendek."""
    text = ", ".join(f"{hour:02d}:00" for hour in hours[:3])
    if len(hours) > 3:
        text += f", dan {len(hours) - 3} jam lain"
    return text


def render_busy_hours(schedules: list[Schedule], selected_date: date) -> None:
    """Tampilkan peta jam sibuk dan celah waktu kosong."""
    st.divider()
    st.header("Peta jam sibuk")
    st.caption(
        "Sebaran kegiatan pada tanggal yang dipilih, dihitung per jam. "
        "Grafik ini membantu melihat jam mana yang padat dan mana yang "
        "masih longgar."
    )
    if not schedules:
        st.info(
            "Belum ada jadwal pada tanggal ini, jadi peta jam sibuk belum "
            "bisa dibuat.",
            icon=":material/event_available:",
        )
        return

    report = ScheduleAnalyzer.busy_hours(schedules)
    peak_text = format_peak_hours(report.peak_hours)
    figure = plot_busy_hours(report)
    st.pyplot(
        figure,
        alt=(
            f"Sebaran {len(schedules)} kegiatan per jam pada "
            f"{selected_date:%d %B %Y}; puncaknya {report.peak_count} "
            f"kegiatan di jam {peak_text}."
        ),
        clear_figure=True,
    )
    st.write(
        f":material/schedule: **Jam tersibuk:** {peak_text} "
        f"({report.peak_count} kegiatan pada jam tersebut)."
    )

    free_slot = ScheduleAnalyzer.longest_free_slot(report)
    active_range = f"{ACTIVE_START_HOUR:02d}:00-{ACTIVE_END_HOUR:02d}:00"
    if free_slot is None:
        st.write(
            f":material/event_busy: Seluruh jam {active_range} sudah terisi kegiatan."
        )
    else:
        st.write(
            f":material/event_available: **Celah terlama:** "
            f"{free_slot.start_hour:02d}:00-{free_slot.end_hour:02d}:00 "
            f"({free_slot.length} jam kosong) — cocok untuk kegiatan yang "
            "butuh fokus."
        )


def render_schedule_table(schedules: list[Schedule]) -> None:
    """Tampilkan seluruh jadwal tanggal terpilih dalam tabel."""
    st.divider()
    with st.expander("Lihat data jadwal dalam tabel"):
        if not schedules:
            st.caption("Tidak ada data untuk ditampilkan.")
            return
        table = pd.DataFrame(
            [
                {
                    "Kegiatan": schedule.title,
                    "Waktu": schedule.schedule_time.strftime("%H:%M"),
                    "Kategori": schedule.category,
                    "Prioritas": schedule.priority,
                    "Catatan": schedule.notes,
                    "Selesai": schedule.completed,
                }
                for schedule in schedules
            ]
        )
        st.dataframe(
            table,
            hide_index=True,
            column_config={
                "Selesai": st.column_config.CheckboxColumn(
                    "Selesai", disabled=True
                ),
            },
            alt="Tabel jadwal harian yang dipilih",
        )


def render_health_form(
    database: Database,
    selected_date: date,
    record: HealthRecord | None,
) -> None:
    """Tampilkan formulir catatan kesehatan harian."""
    with st.form(f"health_{selected_date.isoformat()}"):
        st.subheader(f"Data kesehatan — {selected_date.strftime('%d %B %Y')}")
        st.caption(
            "Kosongkan pengukuran yang belum dilakukan. Air minum dicatat "
            "dalam gelas sekitar 250 ml."
        )
        left, right = st.columns(2)
        with left:
            heart_rate = st.number_input(
                "Detak jantung (BPM)",
                min_value=1,
                max_value=400,
                value=record.heart_rate if record else None,
                step=1,
            )
            weight = st.number_input(
                "Berat badan (kg)",
                min_value=0.1,
                max_value=1000.0,
                value=record.weight if record else None,
                step=0.1,
            )
        with right:
            sleep_hours = st.number_input(
                "Durasi tidur (jam)",
                min_value=0.0,
                max_value=24.0,
                value=record.sleep_hours if record else None,
                step=0.5,
            )
            steps = st.number_input(
                "Jumlah langkah",
                min_value=0,
                max_value=200000,
                value=record.steps if record else None,
                step=100,
            )
            water_glasses = st.number_input(
                "Air minum (gelas)",
                min_value=0,
                max_value=100,
                value=record.water_glasses if record else None,
                step=1,
            )
        notes = st.text_area(
            "Catatan kesehatan",
            value=record.notes if record else "",
            placeholder="Contoh: olahraga, keluhan, atau obat yang dikonsumsi",
        )
        submitted = st.form_submit_button("Simpan data kesehatan", type="primary")

    if not submitted:
        return
    try:
        updated = HealthRecord(
            record_date=selected_date,
            heart_rate=heart_rate,
            weight=weight,
            sleep_hours=sleep_hours,
            steps=steps,
            water_glasses=water_glasses,
            notes=notes,
        )
    except ValidationError as error:
        st.error(str(error))
        return
    database.save_health_record(updated)
    st.session_state["health_saved"] = True
    st.rerun()


def health_history_frame(records: list[HealthRecord]) -> pd.DataFrame:
    """Ubah riwayat kesehatan menjadi tabel siap tampil."""
    return pd.DataFrame(
        [
            {
                "Tanggal": record.record_date,
                "Detak jantung (BPM)": record.heart_rate,
                "Berat (kg)": record.weight,
                "Tidur (jam)": record.sleep_hours,
                "Langkah": record.steps,
                "Air (gelas)": record.water_glasses,
                "Catatan": record.notes,
            }
            for record in records
        ]
    )


def render_health_trends(records: list[HealthRecord]) -> None:
    """Tampilkan panel tren kesehatan harian."""
    st.subheader("Tren kesehatan")
    st.caption(
        "Nilai harian setiap metrik dibandingkan target hariannya "
        "(garis putus-putus). Butuh minimal 2 catatan per metrik."
    )
    figure = plot_health_trends(HealthAnalyzer.trends(records))
    st.pyplot(
        figure,
        alt=(
            "Tren jumlah langkah, durasi tidur, dan air minum per tanggal "
            "dibandingkan target harian (garis putus-putus)."
        ),
        clear_figure=True,
    )


def render_target_chance(records: list[HealthRecord]) -> None:
    """Tampilkan perkiraan peluang mencapai target harian."""
    st.markdown("#### Peluang target tercapai")
    st.caption(
        "Memakai sebaran normal dari riwayat Anda untuk memperkirakan "
        "peluang mencapai target harian."
    )
    metric_label = st.selectbox(
        "Metrik target",
        [metric.label for metric in TARGET_METRICS],
        key="target_metric",
    )
    metric = TARGET_METRICS_BY_LABEL[metric_label]
    target_value = st.number_input(
        f"Target ({metric.unit})",
        min_value=0.0,
        value=float(metric.default),
        step=float(metric.step),
        key=f"target_value_{metric.attribute}",
    )

    result = HealthAnalyzer.target_chance(records, metric, target_value)
    if result.reason == "insufficient":
        st.info(
            f"Butuh minimal {MIN_TARGET_SAMPLES} catatan {metric.label.lower()} "
            f"untuk menghitung peluang (sekarang {result.sample_count})."
        )
    elif result.reason == "constant":
        st.info(
            "Semua catatan bernilai sama, sehingga peluang belum bisa diperkirakan."
        )
    else:
        st.metric(
            f"Peluang ≥ {target_value:g} {metric.unit}",
            f"{result.chance:.0%}",
            border=True,
        )
        st.caption(
            f"Dari {result.sample_count} catatan: rata-rata "
            f"{result.mean:.1f} {metric.unit}, simpangan baku "
            f"{result.standard_deviation:.1f}."
        )


def anomaly_frame(report: AnomalyReport) -> pd.DataFrame:
    """Ubah hasil deteksi anomali menjadi tabel siap tampil."""
    return pd.DataFrame(
        [
            {
                "Tanggal": anomaly.record_date,
                "Metrik": anomaly.metric.label,
                "Nilai": (
                    int(anomaly.value)
                    if anomaly.value.is_integer()
                    else round(anomaly.value, 1)
                ),
                "|z|": round(anomaly.absolute_z, 2),
            }
            for anomaly in report.anomalies
        ]
    )


def render_anomaly_detection(records: list[HealthRecord]) -> None:
    """Tampilkan daftar hari dengan nilai yang menyimpang jauh."""
    st.markdown("#### Deteksi hari tidak biasa")
    st.caption(
        "Hari ditandai jika nilainya menyimpang lebih dari 2 simpangan baku "
        "dari kebiasaan (|z| ≥ 2)."
    )
    report = HealthAnalyzer.detect_anomalies(records)
    if not report.checked_metrics:
        st.info(
            f"Butuh minimal {MIN_OUTLIER_SAMPLES} catatan per metrik sebelum "
            "pola penyimpangan bisa dideteksi."
        )
    elif report.anomalies:
        st.dataframe(
            anomaly_frame(report),
            hide_index=True,
            alt=(
                "Daftar tanggal dengan nilai kesehatan yang menyimpang jauh "
                "dari kebiasaan"
            ),
        )
    else:
        st.write(
            ":material/check_circle: Tidak ada nilai yang menyimpang jauh "
            "pada metrik yang datanya sudah cukup."
        )
        st.caption(f"Metrik yang diperiksa: {', '.join(report.checked_metrics)}.")


def render_health_analysis(
    records: list[HealthRecord],
    record: HealthRecord | None,
) -> None:
    """Tampilkan analisis statistik dan tips kesehatan."""
    st.subheader("Analisis kesehatan")
    st.caption(
        "Perhitungan statistik dari riwayat di atas. Hasilnya perkiraan dari "
        "data yang Anda catat, bukan diagnosis medis."
    )
    chance_column, outlier_column = st.columns(2, gap="large")
    with chance_column:
        render_target_chance(records)
    with outlier_column:
        render_anomaly_detection(records)

    st.subheader("Tips dari catatan hari ini")
    for tip in HealthAnalyzer.tips(record):
        st.write(f":material/lightbulb: {tip}")
    st.caption("Tips bersifat umum, bukan diagnosis medis.")


def render_health_section(database: Database, selected_date: date) -> None:
    """Tampilkan seluruh bagian pantauan kesehatan satu tanggal."""
    st.divider()
    st.header("Pantauan kesehatan")
    st.caption("Pencatatan manual, bukan pengukuran otomatis atau diagnosis medis.")

    record = database.get_health_record(selected_date)
    render_health_form(database, selected_date, record)
    if st.session_state.pop("health_saved", False):
        st.success(
            "Data kesehatan tersimpan. Menyimpan kembali tanggal yang sama "
            "akan memperbarui catatan tersebut."
        )

    records = database.list_health_records()
    if not records:
        st.info("Belum ada catatan kesehatan.")
        return

    st.subheader("Riwayat kesehatan")
    st.dataframe(
        health_history_frame(records),
        hide_index=True,
        alt=(
            "Riwayat pengukuran kesehatan manual per tanggal, terbaru lebih "
            "dahulu"
        ),
    )
    render_health_trends(records)
    render_health_analysis(records, record)


def main() -> None:
    """Susun seluruh halaman aplikasi."""
    st.set_page_config(
        page_title="Rencana Hari",
        page_icon=":material/calendar_month:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    database = get_database()
    selected_date = render_sidebar()

    st.title("Perencanaan jadwal sehari-hari")
    st.caption(f"Agenda untuk **{selected_date.strftime('%d %B %Y')}**")

    schedules = database.list_schedules(selected_date)
    render_summary(ScheduleSummary.from_schedules(schedules))

    form_column, agenda_column = st.columns([1, 1.7], gap="large")
    with form_column:
        render_schedule_form(database, selected_date)
    with agenda_column:
        render_agenda(database, schedules)

    render_busy_hours(schedules, selected_date)
    render_schedule_table(schedules)
    render_health_section(database, selected_date)


if __name__ == "__main__":
    main()