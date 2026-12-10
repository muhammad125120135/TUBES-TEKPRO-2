import sqlite3
from contextlib import closing
from datetime import date, datetime, time
from pathlib import Path

import pandas as pd
import streamlit as st

DB_PATH = Path(__file__).with_name("jadwal_harian.db")
CATEGORIES = ["Pribadi", "Kerja / Kuliah", "Kesehatan", "Keluarga", "Keuangan", "Lainnya"]
PRIORITIES = ["Rendah", "Sedang", "Tinggi"]


@st.cache_resource
def initialize_database() -> str:
    """Create the local SQLite database and its schedule table."""
    with closing(sqlite3.connect(DB_PATH)) as connection:
        connection.execute(
            """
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
        )
        connection.execute(
            """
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
        )
        connection.commit()
    return str(DB_PATH)


def run_query(query: str, params: tuple = ()) -> None:
    with closing(sqlite3.connect(DB_PATH)) as connection:
        connection.execute(query, params)
        connection.commit()


def get_schedules(selected_date: date) -> pd.DataFrame:
    with closing(sqlite3.connect(DB_PATH)) as connection:
        return pd.read_sql_query(
            """
            SELECT id, title, schedule_time, category, priority, notes, completed
            FROM schedules
            WHERE schedule_date = ?
            ORDER BY schedule_time, id
            """,
            connection,
            params=(selected_date.isoformat(),),
        )


def get_summary(selected_date: date) -> tuple[int, int, int]:
    with closing(sqlite3.connect(DB_PATH)) as connection:
        row = connection.execute(
            """
            SELECT
                COUNT(*) AS total,
                COALESCE(SUM(completed), 0) AS completed,
                COALESCE(SUM(CASE WHEN priority = 'Tinggi' AND completed = 0 THEN 1 ELSE 0 END), 0)
                    AS high_priority
            FROM schedules
            WHERE schedule_date = ?
            """,
            (selected_date.isoformat(),),
        ).fetchone()
    return int(row[0]), int(row[1]), int(row[2])


def priority_icon(priority: str) -> str:
    return {"Tinggi": ":material/priority_high:", "Sedang": ":material/remove:", "Rendah": ":material/keyboard_arrow_down:"}[priority]


def is_overdue(schedule_date: date, schedule_time: str, completed: int) -> bool:
    """Return whether an unfinished schedule's planned time has passed."""
    scheduled_at = datetime.combine(schedule_date, time.fromisoformat(schedule_time))
    return not completed and scheduled_at < datetime.now()


st.set_page_config(
    page_title="Rencana Hari",
    page_icon=":material/calendar_month:",
    layout="wide",
    initial_sidebar_state="expanded",
)
initialize_database()

with st.sidebar:
    st.title("Rencana Hari")
    st.caption("Atur waktu agar hari Anda lebih terarah.")
    selected_date = st.date_input("Pilih tanggal", value=date.today(), key="selected_date")
    st.divider()
    st.subheader("Tentang aplikasi")
    st.caption("Data jadwal tersimpan secara lokal di database SQLite (`jadwal_harian.db`).")

st.title("Perencanaan jadwal sehari-hari")
st.caption(f"Agenda untuk **{selected_date.strftime('%d %B %Y')}**")

schedules = get_schedules(selected_date)
total, completed, high_priority = get_summary(selected_date)
remaining = total - completed
overdue = sum(
    is_overdue(selected_date, item.schedule_time, item.completed)
    for item in schedules.itertuples(index=False)
)
metric_1, metric_2, metric_3, metric_4, metric_5 = st.columns(5)
metric_1.metric("Total kegiatan", total, border=True)
metric_2.metric("Sudah selesai", completed, border=True)
metric_3.metric("Belum selesai", remaining, border=True)
metric_4.metric("Terlewat", overdue, border=True)
metric_5.metric("Prioritas tinggi", high_priority, border=True)

left, right = st.columns([1, 1.7], gap="large")

with left:
    with st.container(border=True):
        st.subheader("Tambah jadwal")
        with st.form("add_schedule", clear_on_submit=True, border=False):
            title = st.text_input("Kegiatan", placeholder="Contoh: Olahraga pagi")
            schedule_time = st.time_input("Waktu", value=time(7, 0))
            category = st.selectbox("Kategori", CATEGORIES)
            priority = st.segmented_control("Prioritas", PRIORITIES, default="Sedang")
            notes = st.text_area("Catatan", placeholder="Opsional", height=100)
            submitted = st.form_submit_button(
                "Simpan jadwal", icon=":material/add_circle:", type="primary", width="stretch"
            )

        if submitted:
            if not title.strip():
                st.error("Kegiatan wajib diisi.")
            else:
                run_query(
                    """
                    INSERT INTO schedules (title, schedule_date, schedule_time, category, priority, notes)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title.strip(),
                        selected_date.isoformat(),
                        schedule_time.strftime("%H:%M"),
                        category,
                        priority or "Sedang",
                        notes.strip(),
                    ),
                )
                st.success("Jadwal berhasil disimpan.")
                st.rerun()

with right:
    with st.container(border=True):
        st.subheader("Agenda hari ini")
        if schedules.empty:
            st.info(
                "Belum ada kegiatan untuk tanggal ini. Tambahkan jadwal dari formulir di sebelah kiri.",
                icon=":material/event_available:",
            )
        else:
            for item in schedules.itertuples(index=False):
                overdue_item = is_overdue(selected_date, item.schedule_time, item.completed)
                status_icon = (
                    ":material/check_circle:"
                    if item.completed
                    else ":material/warning:" if overdue_item else ":material/radio_button_unchecked:"
                )
                with st.container(border=True):
                    info_col, action_col = st.columns([5, 1], vertical_alignment="center")
                    with info_col:
                        title_text = f"~~{item.title}~~" if item.completed else item.title
                        st.markdown(f"#### {status_icon} {item.schedule_time} — {title_text}")
                        status_text = "Selesai" if item.completed else "Terlewat" if overdue_item else "Belum selesai"
                        st.caption(
                            f"{priority_icon(item.priority)} {item.priority} · "
                            f":material/label: {item.category} · {status_text}"
                        )
                        if item.notes:
                            st.write(item.notes)
                    with action_col:
                        if not item.completed:
                            if st.button(
                                "Selesai",
                                key=f"complete_{item.id}",
                                icon=":material/check:",
                                width="stretch",
                            ):
                                run_query("UPDATE schedules SET completed = 1 WHERE id = ?", (item.id,))
                                st.rerun()
                        else:
                            if st.button(
                                "Batal",
                                key=f"undo_{item.id}",
                                icon=":material/undo:",
                                width="stretch",
                            ):
                                run_query("UPDATE schedules SET completed = 0 WHERE id = ?", (item.id,))
                                st.rerun()
                        if st.button(
                            "Hapus",
                            key=f"delete_{item.id}",
                            icon=":material/delete:",
                            width="stretch",
                        ):
                            run_query("DELETE FROM schedules WHERE id = ?", (item.id,))
                            st.rerun()

st.divider()
with st.expander("Lihat data jadwal dalam tabel"):
    schedules = get_schedules(selected_date)
    if schedules.empty:
        st.caption("Tidak ada data untuk ditampilkan.")
    else:
        table = schedules.rename(
            columns={
                "title": "Kegiatan",
                "schedule_time": "Waktu",
                "category": "Kategori",
                "priority": "Prioritas",
                "notes": "Catatan",
                "completed": "Selesai",
            }
        ).drop(columns="id")
        table["Selesai"] = table["Selesai"].astype(bool)
        st.dataframe(
            table,
            hide_index=True,
            column_config={
                "Selesai": st.column_config.CheckboxColumn("Selesai", disabled=True),
            },
            alt="Tabel jadwal harian yang dipilih",
        )

st.divider()
st.header("Pantauan kesehatan")
st.caption("Pencatatan manual, bukan pengukuran otomatis atau diagnosis medis.")

with closing(sqlite3.connect(DB_PATH)) as connection:
    connection.row_factory = sqlite3.Row
    health_row = connection.execute(
        "SELECT * FROM health_records WHERE record_date = ?",
        (selected_date.isoformat(),),
    ).fetchone()
health = dict(health_row) if health_row else {}

with st.form(f"health_{selected_date.isoformat()}"):
    st.subheader(f"Data kesehatan — {selected_date.strftime('%d %B %Y')}")
    st.caption("Kosongkan pengukuran yang belum dilakukan. Air minum dicatat dalam gelas sekitar 250 ml.")
    health_left, health_right = st.columns(2)
    with health_left:
        heart_rate = st.number_input("Detak jantung (BPM)", min_value=1, max_value=400, value=health.get("heart_rate"), step=1)
        weight = st.number_input("Berat badan (kg)", min_value=0.1, max_value=1000.0, value=health.get("weight"), step=0.1)
    with health_right:
        sleep_hours = st.number_input("Durasi tidur (jam)", min_value=0.0, max_value=24.0, value=health.get("sleep_hours"), step=0.5)
        steps = st.number_input("Jumlah langkah", min_value=0, max_value=200000, value=health.get("steps"), step=100)
        water_glasses = st.number_input("Air minum (gelas)", min_value=0, max_value=100, value=health.get("water_glasses"), step=1)
    health_notes = st.text_area("Catatan kesehatan", value=health.get("notes", ""), placeholder="Contoh: olahraga, keluhan, atau obat yang dikonsumsi")
    save_health = st.form_submit_button("Simpan data kesehatan", type="primary")

if save_health:
    measurements = (heart_rate, weight, sleep_hours, steps, water_glasses)
    if all(value is None for value in measurements) and not health_notes.strip():
        st.error("Isi setidaknya satu pengukuran atau catatan kesehatan.")
    else:
        run_query(
            """
            INSERT INTO health_records
                (record_date, heart_rate, weight, sleep_hours, steps, water_glasses, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(record_date) DO UPDATE SET
                heart_rate = excluded.heart_rate, weight = excluded.weight,
                sleep_hours = excluded.sleep_hours, steps = excluded.steps,
                water_glasses = excluded.water_glasses, notes = excluded.notes
            """,
            (selected_date.isoformat(), *measurements, health_notes.strip()),
        )
        st.session_state["health_saved"] = True
        st.rerun()

if st.session_state.pop("health_saved", False):
    st.success("Data kesehatan tersimpan. Menyimpan kembali tanggal yang sama akan memperbarui catatan tersebut.")

with closing(sqlite3.connect(DB_PATH)) as connection:
    health_history = pd.read_sql_query(
        """
        SELECT record_date, heart_rate, weight, sleep_hours, steps, water_glasses, notes
        FROM health_records
        ORDER BY record_date DESC
        """,
        connection,
    )
if health_history.empty:
    st.info("Belum ada catatan kesehatan.")
else:
    st.subheader("Riwayat kesehatan")
    st.dataframe(
        health_history.rename(columns={
            "record_date": "Tanggal", "heart_rate": "Detak jantung (BPM)",
            "weight": "Berat (kg)", "sleep_hours": "Tidur (jam)",
            "steps": "Langkah", "water_glasses": "Air (gelas)", "notes": "Catatan",
        }),
        hide_index=True,
        alt="Riwayat pengukuran kesehatan manual per tanggal, terbaru terlebih dahulu",
    )

    st.subheader("Tips dari catatan hari ini")
    tips = []
    if health.get("sleep_hours") is not None and health["sleep_hours"] < 7:
        tips.append("Usahakan tidur 7–9 jam dan pertahankan jam tidur yang konsisten.")
    if health.get("steps") is not None and health["steps"] < 5000:
        tips.append("Coba tambah gerak ringan, misalnya berjalan singkat atau peregangan di sela aktivitas.")
    if health.get("water_glasses") is not None and health["water_glasses"] < 6:
        tips.append("Siapkan botol minum dan minum secara berkala sepanjang hari.")
    if health.get("heart_rate") is not None:
        tips.append("Ukur detak jantung saat kondisi dan waktu yang sama agar perbandingan antartanggal lebih konsisten.")
    if not tips:
        tips.append("Catat data secara konsisten agar Anda dapat melihat pola kebiasaan dari waktu ke waktu.")
    for tip in tips:
        st.write(f":material/lightbulb: {tip}")
    st.caption("Tips bersifat umum, bukan diagnosis medis.")
