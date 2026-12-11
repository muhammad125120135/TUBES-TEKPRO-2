# Rencana Hari — Perencanaan Jadwal & Pantauan Kesehatan

Aplikasi web sederhana berbasis **Streamlit** untuk mengatur jadwal harian sekaligus mencatat dan menganalisis data kesehatan. Semua data disimpan secara lokal di database **SQLite** (`jadwal_harian.db`), tanpa server atau layanan cloud.

## Fitur

### 1. Perencanaan jadwal
- Tambah kegiatan dengan waktu, kategori, prioritas, dan catatan.
- Kategori: Pribadi, Kerja / Kuliah, Kesehatan, Keluarga, Keuangan, Lainnya.
- Prioritas: Rendah, Sedang, Tinggi.
- Tandai kegiatan **Selesai**, batalkan (**Batal**), atau **Hapus**.
- Kegiatan yang belum selesai dan waktunya sudah lewat otomatis berstatus **Terlewat**.
- Ringkasan harian: total kegiatan, sudah selesai, belum selesai, terlewat, dan jumlah prioritas tinggi.
- Lihat seluruh jadwal tanggal terpilih dalam bentuk tabel.

### 2. Peta jam sibuk
- Diagram batang (Matplotlib) sebaran jumlah kegiatan per jam.
- Menampilkan **jam tersibuk** pada hari tersebut.
- Menghitung **celah waktu kosong terlama** pada rentang 06:00–22:00.

### 3. Pantauan kesehatan
- Pencatatan manual per tanggal: detak jantung, berat badan, durasi tidur, jumlah langkah, air minum, dan catatan.
- Menyimpan ulang pada tanggal yang sama akan **memperbarui** catatan (upsert), bukan membuat duplikat.
- Riwayat kesehatan ditampilkan terbaru lebih dahulu.
- **Tren kesehatan** (Matplotlib): grafik garis tidur, langkah, dan air minum per tanggal beserta garis target harian.

### 4. Analisis kesehatan
- **Peluang target tercapai** — memakai sebaran normal dari riwayat (rata-rata & simpangan baku) untuk memperkirakan peluang mencapai target langkah, tidur, atau air minum. Butuh minimal 3 catatan.
- **Deteksi hari tidak biasa** — menandai nilai yang menyimpang dengan `|z| ≥ 2` dari kebiasaan. Butuh minimal 7 catatan per metrik.
- **Tips** — saran umum berdasarkan data hari terpilih.

> Analisis bersifat perkiraan statistik dari data yang dicatat sendiri, **bukan diagnosis medis**.

## Teknologi

| Komponen | Keterangan |
| --- | --- |
| Python | 3.1x |
| Streamlit | `>=1.57.0` — antarmuka web |
| pandas | `>=2.0.0` — pengolahan tabel & query SQL |
| NumPy | `>=2.0.0` — histogram, array |
| SciPy | `>=1.16.0` — distribusi normal & z-score |
| Matplotlib | `>=3.8.0` — grafik jam sibuk & tren kesehatan (`st.pyplot`) |
| SQLite | database lokal bawaan Python (`sqlite3`) |

## Struktur Proyek

```
TUBES TEKPRO 2/
├── app.py                 # Seluruh logika & UI aplikasi
├── jadwal_harian.db       # Database SQLite (dibuat otomatis saat pertama dijalankan)
├── requirements.txt       # Dependensi Python
├── .streamlit/
│   └── config.toml        # Tema tampilan (warna, radius, dsb.)
├── streamlit.out.log      # Log output server Streamlit
└── streamlit.err.log      # Log error server Streamlit
```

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

3. Jalankan aplikasi:
   ```bash
   streamlit run app.py
   ```

4. Buka alamat yang muncul di terminal (biasanya `http://localhost:8501`).

Database `jadwal_harian.db` akan dibuat otomatis pada saat pertama aplikasi dijalankan.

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

## Catatan

- Satu baris `health_records` per tanggal; menyimpan ulang akan memperbarui data yang ada.
- Metrik yang dikosongkan disimpan sebagai `NULL` dan diabaikan pada perhitungan statistik.
- Semua perhitungan dilakukan di sisi aplikasi (in-memory) setelah data dibaca dari SQLite.
