import sqlite3
from contextlib import closing
from datetime import date, datetime, time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import streamlit as st
from matplotlib import dates as mdates
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
from scipy import stats

DB_PATH = Path(__file__).with_name("jadwal_harian.db")
CATEGORIES = ["Pribadi", "Kerja / Kuliah", "Kesehatan", "Keluarga", "Keuangan", "Lainnya"]
PRIORITIES = ["Rendah", "Sedang", "Tinggi"]

# Target harian untuk fitur "Peluang target tercapai" (semakin tinggi semakin baik).
TARGET_METRICS = {
    "Jumlah langkah": {"column": "steps", "unit": "langkah", "default": 8000.0, "step": 500.0},
    "Durasi tidur": {"column": "sleep_hours", "unit": "jam", "default": 7.0, "step": 0.5},
    "Air minum": {"column": "water_glasses", "unit": "gelas", "default": 8.0, "step": 1.0},
}

# Metrik yang diperiksa pada fitur "Deteksi hari tidak biasa".
OUTLIER_METRICS = [
    ("Detak jantung (BPM)", "heart_rate"),
    ("Berat (kg)", "weight"),
    ("Tidur (jam)", "sleep_hours"),
    ("Langkah", "steps"),
    ("Air (gelas)", "water_glasses"),
]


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


def style_figure(figure: plt.Figure) -> plt.Figure:
    """Make a Matplotlib figure blend in with the app theme."""
    figure.patch.set_alpha(0)
    for axes in figure.axes:
        axes.set_facecolor("none")
        axes.grid(axis="y", color="#C9D8C7", linewidth=0.8)
        axes.set_axisbelow(True)
        for side in ("top", "right"):
            axes.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            axes.spines[side].set_color("#B8CEB4")
        axes.tick_params(colors="#1C2B22", labelsize=9)
        axes.xaxis.label.set_color("#1C2B22")
        axes.yaxis.label.set_color("#1C2B22")
        axes.title.set_color("#1C2B22")
    return figure


def render_health_trends(history: pd.DataFrame) -> None:
    """Draw one Matplotlib trend chart per daily target metric."""
    trend = history.sort_values("record_date").copy()
    trend["record_date"] = pd.to_datetime(trend["record_date"])

    figure, axes_list = plt.subplots(1, len(TARGET_METRICS), figsize=(11, 2.9), sharex=True)
    for axes, (label, config) in zip(axes_list, TARGET_METRICS.items()):
        series = trend[["record_date", config["column"]]].dropna()
        axes.set_title(f"{label} — target {config['default']:g} {config['unit']}", fontsize=10)
        axes.set_ylabel(config["unit"])
        axes.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        axes.tick_params(axis="x", labelsize=8)
        if len(series) < 2:
            axes.text(
                0.5,
                0.5,
                "Butuh minimal 2 catatan",
                ha="center",
                va="center",
                transform=axes.transAxes,
                fontsize=9,
                color="#5B6B60",
            )
            continue
        axes.plot(
            series["record_date"],
            series[config["column"]],
            color="#2F6B4F",
            marker="o",
            markersize=4,
            linewidth=1.8,
        )
        axes.axhline(config["default"], color="#D99145", linestyle="--", linewidth=1.2)

    style_figure(figure)
    figure.tight_layout()
    st.pyplot(
        figure,
        alt=(
            "Tren jumlah langkah, durasi tidur, dan air minum per tanggal "
            "dibandingkan target harian (garis putus-putus)."
        ),
    )
    plt.close(figure)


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
st.header("Peta jam sibuk")
st.caption(
    "Sebaran kegiatan pada tanggal yang dipilih, dihitung per jam. "
    "Grafik ini membantu melihat jam mana yang padat dan mana yang masih longgar."
)

if schedules.empty:
    st.info(
        "Belum ada jadwal pada tanggal ini, jadi peta jam sibuk belum bisa dibuat.",
        icon=":material/event_available:",
    )
else:
    schedule_hours = np.array(
        [int(item.schedule_time.split(":")[0]) for item in schedules.itertuples(index=False)]
    )
    hour_counts, _ = np.histogram(schedule_hours, bins=np.arange(25))

    peak_count = int(hour_counts.max())
    peak_hours = np.flatnonzero(hour_counts == peak_count)
    peak_text = ", ".join(f"{hour:02d}:00" for hour in peak_hours[:3])
    if peak_hours.size > 3:
        peak_text += f", dan {peak_hours.size - 3} jam lain"

    figure, axes = plt.subplots(figsize=(10, 2.6))
    axes.bar(range(24), hour_counts, color="#2F6B4F", width=0.8)
    axes.set_xticks(range(0, 24, 2))
    axes.set_xticklabels([f"{hour:02d}:00" for hour in range(0, 24, 2)])
    axes.set_xlabel("Jam")
    axes.set_ylabel("Jumlah kegiatan")
    axes.yaxis.set_major_locator(MaxNLocator(integer=True))
    axes.set_ylim(0, peak_count + 1)
    style_figure(figure)
    figure.tight_layout()
    st.pyplot(
        figure,
        alt=(
            f"Sebaran {total} kegiatan per jam pada {selected_date:%d %B %Y}; "
            f"puncaknya {peak_count} kegiatan di jam {peak_text}."
        ),
    )
    plt.close(figure)

    st.write(
        f":material/schedule: **Jam tersibuk:** {peak_text} "
        f"({peak_count} kegiatan pada jam tersebut)."
    )

    # Cari celah kosong terpanjang pada rentang 06:00-22:00.
    free_hours = hour_counts[6:22] == 0
    longest_len = longest_start = current_len = current_start = 0
    for offset, is_free in enumerate(free_hours):
        if is_free:
            if current_len == 0:
                current_start = offset
            current_len += 1
            if current_len > longest_len:
                longest_len, longest_start = current_len, current_start
        else:
            current_len = 0

    if longest_len == 0:
        st.write(":material/event_busy: Seluruh jam 06:00-22:00 sudah terisi kegiatan.")
    else:
        free_start = 6 + longest_start
        st.write(
            f":material/event_available: **Celah terlama:** "
            f"{free_start:02d}:00-{free_start + longest_len:02d}:00 "
            f"({longest_len} jam kosong) — cocok untuk kegiatan yang butuh fokus."
        )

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

    st.subheader("Tren kesehatan")
    st.caption(
        "Nilai harian dibandingkan target: tidur 7 jam, 8.000 langkah, dan 8 gelas air "
        "(garis putus-putus). Butuh minimal 2 catatan per metrik."
    )
    render_health_trends(health_history)

    st.subheader("Analisis kesehatan")
    st.caption(
        "Perhitungan statistik dari riwayat di atas. Hasilnya perkiraan dari data yang Anda catat, "
        "bukan diagnosis medis."
    )
    chance_col, outlier_col = st.columns(2, gap="large")

    with chance_col:
        st.markdown("#### Peluang target tercapai")
        st.caption("Memakai sebaran normal dari riwayat Anda untuk memperkirakan peluang mencapai target harian.")
        metric_label = st.selectbox("Metrik target", list(TARGET_METRICS), key="target_metric")
        metric_config = TARGET_METRICS[metric_label]
        target_value = st.number_input(
            f"Target ({metric_config['unit']})",
            min_value=0.0,
            value=float(metric_config["default"]),
            step=float(metric_config["step"]),
            key=f"target_value_{metric_config['column']}",
        )

        samples = health_history[metric_config["column"]].dropna().to_numpy(dtype=float)
        if samples.size < 3:
            st.info(
                f"Butuh minimal 3 catatan {metric_label.lower()} untuk menghitung peluang "
                f"(sekarang {samples.size})."
            )
        elif samples.std(ddof=1) == 0:
            st.info("Semua catatan bernilai sama, sehingga peluang belum bisa diperkirakan.")
        else:
            mean = samples.mean()
            std = samples.std(ddof=1)
            # norm.sf = peluang nilai >= target pada distribusi normal.
            chance = float(stats.norm.sf(target_value, loc=mean, scale=std))
            st.metric(
                f"Peluang ≥ {target_value:g} {metric_config['unit']}",
                f"{chance:.0%}",
                border=True,
            )
            st.caption(
                f"Dari {samples.size} catatan: rata-rata {mean:.1f} {metric_config['unit']}, "
                f"simpangan baku {std:.1f}."
            )

    with outlier_col:
        st.markdown("#### Deteksi hari tidak biasa")
        st.caption("Hari ditandai jika nilainya menyimpang lebih dari 2 simpangan baku dari kebiasaan (|z| ≥ 2).")

        outlier_rows = []
        checked_metrics = []
        for label, column in OUTLIER_METRICS:
            metric_data = health_history[["record_date", column]].dropna()
            # Dengan 7 catatan, nilai |z| baru mungkin melewati 2.
            if len(metric_data) < 7:
                continue
            checked_metrics.append(label)
            z_scores = np.abs(stats.zscore(metric_data[column].to_numpy(dtype=float), ddof=1))
            for record_date, value, score in zip(metric_data["record_date"], metric_data[column], z_scores):
                if score >= 2:
                    outlier_rows.append(
                        {
                            "Tanggal": record_date,
                            "Metrik": label,
                            "Nilai": value,
                            "|z|": round(float(score), 2),
                        }
                    )

        if not checked_metrics:
            st.info("Butuh minimal 7 catatan per metrik sebelum pola penyimpangan bisa dideteksi.")
        elif outlier_rows:
            st.dataframe(
                pd.DataFrame(outlier_rows).sort_values("|z|", ascending=False),
                hide_index=True,
                alt="Daftar tanggal dengan nilai kesehatan yang menyimpang jauh dari kebiasaan",
            )
        else:
            st.write(
                ":material/check_circle: Tidak ada nilai yang menyimpang jauh pada metrik yang datanya sudah cukup."
            )
            st.caption(f"Metrik yang diperiksa: {', '.join(checked_metrics)}.")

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
