# Rencana Hari — Perencanaan Jadwal & Pantauan Kesehatan

Aplikasi web **Streamlit** untuk mengatur jadwal harian sekaligus mencatat dan
menganalisis data kesehatan. Seluruh data disimpan lokal di SQLite, perhitungan
memakai NumPy & SciPy, dan grafik dibuat dengan Matplotlib.

Proyek ini disusun modular dengan paradigma OOP: aturan domain, akses database,
komputasi, dan visualisasi dipisahkan ke paket `modules/`, sedangkan `app.py`
hanya mengurus tampilan dan orkestrasi.

## Fitur

### 1. Perencanaan jadwal
- Tambah kegiatan dengan waktu, kategori, prioritas, dan catatan.
- Kategori: Pribadi, Kerja / Kuliah, Kesehatan, Keluarga, Keuangan, Lainnya.
- Prioritas: Rendah, Sedang, Tinggi.
- Tandai **Selesai**, batalkan (**Batal**), atau **Hapus** kegiatan.
- Kegiatan yang belum selesai dan waktunya sudah lewat otomatis berstatus
  **Terlewat**.
- Ringkasan harian: total, sudah selesai, belum selesai, terlewat, dan jumlah
  prioritas tinggi yang belum selesai.
- Tabel seluruh jadwal tanggal terpilih.

### 2. Peta jam sibuk
- Histogram jumlah kegiatan per jam (Matplotlib).
- Menampilkan **jam tersibuk**.
- Menghitung **celah waktu kosong terlama** pada rentang 06:00–22:00.

### 3. Pantauan kesehatan
- Pencatatan manual per tanggal: detak jantung, berat badan, durasi tidur,
  jumlah langkah, air minum, dan catatan.
- Menyimpan ulang pada tanggal yang sama akan **memperbarui** catatan (upsert).
- Riwayat kesehatan ditampilkan terbaru lebih dahulu.
- **Tren kesehatan**: panel garis tidur, langkah, dan air minum per tanggal
  beserta garis target harian.

### 4. Analisis kesehatan
- **Peluang target tercapai** — sebaran normal dari riwayat (rata-rata dan
  simpangan baku) untuk memperkirakan peluang mencapai target. Butuh minimal 3
  catatan.
- **Deteksi hari tidak biasa** — menandai nilai dengan `|z| ≥ 2`. Butuh minimal
  7 catatan per metrik.
- **Tips** — saran umum berdasarkan catatan hari terpilih.

> Analisis bersifat perkiraan statistik dari data yang dicatat sendiri, **bukan
> diagnosis medis**.

## Struktur Proyek

```text
.
├── app.py                     # UI & orkestrasi Streamlit
├── .streamlit/
│   └── config.toml            # Tema tampilan
├── modules/
│   ├── __init__.py
│   ├── models.py              # Model OOP + validasi domain
│   ├── database.py            # Enkapsulasi SQLite
│   ├── analyzer.py            # Komputasi NumPy & SciPy
│   └── visualizer.py          # Grafik Matplotlib
├── data/
│   └── jadwal_harian.db       # Database SQLite (dibuat otomatis)
├── requirements.txt
├── README.md
└── .gitignore
```

| Berkas | Tanggung jawab |
| --- | --- |
| `app.py` | Widget Streamlit, tata letak, pesan, dan orkestrasi. **Tanpa** SQL mentah dan **tanpa** rumus statistik. |
| `modules/models.py` | Entitas domain, konstanta kategori/prioritas/metrik, dan validasi. Murni Python. |
| `modules/database.py` | Satu-satunya tempat SQL: koneksi, inisialisasi tabel, CRUD jadwal, upsert kesehatan. Mengembalikan objek model. |
| `modules/analyzer.py` | Histogram jam sibuk, celah kosong, peluang target, tren, deteksi anomali, dan tips. |
| `modules/visualizer.py` | Styling dan pembuatan `Figure` Matplotlib; tidak mengenal Streamlit. |

Alur data:

```text
app.py ──> Database  ──> SQLite (data/jadwal_harian.db)
   │           │
   │           └──> list[Schedule] / list[HealthRecord]  (models)
   │                        │
   └──> Analyzer <──────────┘  ──> laporan analisis
             │
             └──> Visualizer ──> matplotlib.figure.Figure ──> st.pyplot
```

## Desain OOP

- `DomainModel` adalah *abstract base class* berbentuk `dataclass(frozen=True)`.
  Metode abstrak `validate()` dipanggil otomatis lewat `__post_init__`, sehingga
  objek tidak pernah ada dalam keadaan tidak valid.
- `Schedule(DomainModel)` memvalidasi judul, tanggal, waktu, kategori, dan
  prioritas. Perilaku turunan: `scheduled_at()`, `is_overdue()`,
  `status_label()`, dan `from_row()`.
- `HealthRecord(DomainModel)` memvalidasi rentang tiap pengukuran
  (`heart_rate`, `weight`, `sleep_hours`, `steps`, `water_glasses`) dan
  menolak catatan yang benar-benar kosong.
- `ScheduleSummary` menghitung ringkasan agenda lewat
  `ScheduleSummary.from_schedules()` — angka di UI tidak dihitung manual.
- `TargetMetric` dan `OutlierMetric` adalah konfigurasi metrik berbentuk
  *value object*, dipakai bersama oleh analyzer dan UI.
- Pelanggaran aturan domain dilempar sebagai `ValidationError` (turunan
  `ValueError`) dan ditampilkan sebagai `st.error` oleh `app.py`.

Objek model bersifat *immutable*: perubahan status dilakukan lewat
`Database.set_completed()`, bukan dengan memutasi objek.

## Analisis Komputasi (C4) — NumPy & SciPy

| Fitur | Metode | Pustaka |
| --- | --- | --- |
| Sebaran kegiatan per jam | `np.histogram` 24 bin | NumPy |
| Celah jam kosong terpanjang | pemindaian larik boolean pada 06:00–22:00 | NumPy |
| Peluang target tercapai | `scipy.stats.norm.sf` dengan `loc=mean`, `scale=std` | SciPy |
| Deteksi hari tidak biasa | `scipy.stats.zscore` (`ddof=1`), ambang `|z| ≥ 2` | SciPy |
| Tren kesehatan | larik `datetime64[D]` dan nilai `float64` | NumPy |

Ringkasan rumus:

- Peluang target: `P(X ≥ target) = norm.sf(target, loc=μ, scale=σ)`, dengan
  μ dan σ (simpangan baku sampel) dihitung dari riwayat metrik terkait.
- Z-score: `z = (x − μ) / σ`. Nilai dengan `|z| ≥ 2` dianggap menyimpang.
- Nilai dengan variasi nol (semua catatan sama) dilewati agar z-score tidak
  menghasilkan `NaN`.

## Teknologi

| Komponen | Versi minimum | Keterangan |
| --- | --- | --- |
| Python | 3.10+ | `match` tidak dipakai, tetapi sintaks `X \| None` digunakan |
| Streamlit | `>=1.57.0` | Antarmuka web, caching `@st.cache_resource` |
| pandas | `>=2.0.0` | Tabel riwayat dan jadwal |
| NumPy | `>=2.0.0` | Histogram, larik, deret waktu |
| SciPy | `>=1.16.0` | Distribusi normal dan z-score |
| Matplotlib | `>=3.8.0` | Grafik jam sibuk dan tren (`st.pyplot`) |

Versi yang dipakai saat pengujian: Streamlit 1.68.0, pandas 2.3.3, NumPy 2.5.3,
SciPy 1.18.1, Matplotlib 3.11.2.

## Menjalankan Aplikasi

1. (Opsional) Buat virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate      # Windows
   # source .venv/bin/activate # Linux/macOS
   ```

2. Pasang dependensi:
   ```bash
   pip install -r requirements.txt
   ```

3. Jalankan:
   ```bash
   streamlit run app.py
   ```

4. Buka `http://localhost:8501`.

Folder `data/` dan berkas `jadwal_harian.db` dibuat otomatis saat aplikasi
pertama kali dijalankan.

## Skema Database

### Tabel `schedules`
| Kolom | Tipe | Keterangan |
| --- | --- | --- |
| `id` | INTEGER | Primary key, auto increment |
| `title` | TEXT | Nama kegiatan |
| `schedule_date` | TEXT | Tanggal (`YYYY-MM-DD`) |
| `schedule_time` | TEXT | Waktu (`HH:MM`) |
| `category` | TEXT | Kategori kegiatan |
| `priority` | TEXT | Prioritas |
| `notes` | TEXT | Catatan tambahan |
| `completed` | INTEGER | `1` selesai, `0` belum |
| `created_at` | TEXT | Waktu dibuat |

### Tabel `health_records`
| Kolom | Tipe | Keterangan |
| --- | --- | --- |
| `record_date` | TEXT | Primary key, tanggal (`YYYY-MM-DD`) |
| `heart_rate` | INTEGER | Detak jantung (BPM) |
| `weight` | REAL | Berat badan (kg) |
| `sleep_hours` | REAL | Durasi tidur (jam) |
| `steps` | INTEGER | Jumlah langkah |
| `water_glasses` | INTEGER | Air minum (gelas) |
| `notes` | TEXT | Catatan kesehatan |

Satu baris `health_records` per tanggal; menyimpan ulang memperbarui baris yang
sama. Metrik kosong disimpan sebagai `NULL` dan diabaikan pada perhitungan.

## Pengujian Modul Tanpa Streamlit

Lapisan domain, database, analyzer, dan visualizer tidak bergantung pada
Streamlit sehingga bisa diuji langsung:

```python
from datetime import date, time
from modules.analyzer import ScheduleAnalyzer
from modules.database import Database
from modules.models import Schedule

db = Database("data/jadwal_harian.db")
db.initialize()
db.add_schedule(Schedule("Olahraga pagi", date.today(), time(7, 0)))

report = ScheduleAnalyzer.busy_hours(db.list_schedules(date.today()))
print(report.peak_hours, report.peak_count)
```

## Catatan

- Tema tampilan diatur di `.streamlit/config.toml` dan tidak diubah oleh
  refactor ini.
- `get_database()` memakai `@st.cache_resource` sehingga inisialisasi database
  hanya berjalan sekali per proses.
- Grafik Matplotlib bersifat statis (tanpa tooltip/zoom) dan dibuat transparan
  agar menyatu dengan tema terang aplikasi.
- `.gitignore` mengabaikan `__pycache__/`, `*.pyc`, `*.log`, dan `.venv/`.
- Berkas `streamlit.out.log` dan `streamlit.err.log` adalah artefak runtime,
  bukan bagian dari kode sumber.