import os
import json
import logging
import pandas as pd
import numpy as np
from pathlib import Path
 
# ── Konfigurasi logging ────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("SIET-ETL")
 
DATA_DIR   = Path(__file__).parent / "data"
OUTPUT_DIR = Path(__file__).parent / "static" / "data"
OUTPUT_FILE = OUTPUT_DIR / "siet_data.json"
 
 
# ══════════════════════════════════════════════════════════════════════════
#  EXTRACT
# ══════════════════════════════════════════════════════════════════════════
 
def extract_kemiskinan() -> pd.DataFrame:
    """Ekstrak data keluarga miskin per kecamatan (2023-2025).

    Sejak v6 menggunakan kemiskinan_wide.csv (hasil wrangling) sebagai pengganti
    kemiskinan_kecamatan.csv (lama).

    Keunggulan data baru:
    - Header 1 baris bersih, pd.read_csv langsung tanpa parsing manual
    - Nilai integer sudah benar (tidak ada bug trailing zero titik ribuan)
    - Kolom tambahan: delta_2023_2024, delta_2024_2025, delta_total,
      pct_perubahan_total, tren, risiko_2025
    """
    log.info("Ekstrak: kemiskinan_wide.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "kemiskinan_wide.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    # Rename kolom tahun agar konsisten dengan nama field yang dipakai
    # kecamatan_summary, dashboard, dan tren_kemiskinan
    df = df.rename(columns={
        "tahun_2023": "kemiskinan_2023",
        "tahun_2024": "kemiskinan_2024",
        "tahun_2025": "kemiskinan_2025",
    })
    log.info(f"  → {len(df)} kecamatan")
    return df
def extract_nib_wide() -> pd.DataFrame:
    """
    Ekstrak nib_wide.csv — data bulanan hasil wrangling.
    Menggantikan nib_bulanan.csv (lama).
    Kolom: kode_kecamatan_kemendagri, kode_kecamatan_bps, kecamatan,
            tahun, bulan_num, periode, kuartal,
            jumlah_nib_besar, jumlah_nib_kecil, jumlah_nib_menengah, jumlah_nib_mikro,
            total_nib, pct_mikro, pct_kecil, pct_menengah, pct_besar, growth_pct_mom
    """
    log.info("Ekstrak: nib_wide.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "nib_wide.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    # Rename kolom skala agar konsisten dengan fungsi transform yang sudah ada
    df = df.rename(columns={
        "jumlah_nib_mikro":    "banyaknya_jumlah_nib_usaha_mikro",
        "jumlah_nib_kecil":    "banyaknya_jumlah_nib_usaha_kecil",
        "jumlah_nib_menengah": "banyaknya_jumlah_nib_usaha_menengah",
        "jumlah_nib_besar":    "banyaknya_jumlah_nib_usaha_besar",
    })
    log.info(f"  → {len(df)} baris ({df['kecamatan'].nunique()} kecamatan, "
             f"tahun: {sorted(df['tahun'].unique().tolist())})")
    return df


def extract_nib_long() -> pd.DataFrame:
    """
    Ekstrak nib_long.csv — format tidy/long hasil wrangling.
    Kolom: kode_kecamatan_kemendagri, kode_kecamatan_bps, kecamatan,
            jumlah_nib, periode, tahun, skala_usaha, bulan_num, kuartal
    Digunakan sebagai sumber alternatif untuk analisis per-skala usaha.
    """
    log.info("Ekstrak: nib_long.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "nib_long.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    log.info(f"  → {len(df)} baris")
    return df


def aggregate_nib_tahunan(nib_wide_df: pd.DataFrame) -> pd.DataFrame:
    """
    Hitung agregat tahunan dari nib_wide.csv (pengganti nib_tahunan.csv).
    Menjumlahkan semua bulan per kecamatan per tahun, lalu hitung growth YoY.
    Hanya tahun dengan 12 bulan penuh yang diberi kategori_aktivitas bermakna.
    """
    log.info("Aggregate: nib_tahunan dari nib_wide (bulanan)")
    grp = (
        nib_wide_df.groupby(["kecamatan", "tahun"], as_index=False)
        .agg(
            banyaknya_jumlah_nib_usaha_mikro    =("banyaknya_jumlah_nib_usaha_mikro",    "sum"),
            banyaknya_jumlah_nib_usaha_kecil    =("banyaknya_jumlah_nib_usaha_kecil",    "sum"),
            banyaknya_jumlah_nib_usaha_menengah =("banyaknya_jumlah_nib_usaha_menengah", "sum"),
            banyaknya_jumlah_nib_usaha_besar    =("banyaknya_jumlah_nib_usaha_besar",    "sum"),
            total_nib                            =("total_nib",                           "sum"),
            bulan_count                          =("bulan_num",                           "nunique"),
        )
        .sort_values(["kecamatan", "tahun"])
    )

    # Hitung growth YoY per kecamatan
    grp["growth_pct_yoy"] = (
        grp.groupby("kecamatan")["total_nib"]
        .pct_change() * 100
    ).round(1)

    # Kategori aktivitas hanya untuk tahun dengan 12 bulan penuh
    def kategori(row):
        if row["bulan_count"] < 12:
            return "-"
        g = row["growth_pct_yoy"]
        if pd.isna(g):
            return "-"
        if g >= 100:  return "Sangat Tinggi"
        if g >= 50:   return "Tinggi"
        if g >= 20:   return "Sedang"
        if g >= 0:    return "Rendah"
        return "-"

    grp["kategori_aktivitas"] = grp.apply(kategori, axis=1)
    grp = grp.drop(columns=["bulan_count"])

    log.info(f"  → {len(grp)} baris ({grp['kecamatan'].nunique()} kecamatan, "
             f"tahun: {sorted(grp['tahun'].unique().tolist())})")
    return grp
 
 
def extract_ketenagakerjaan() -> pd.DataFrame:
    log.info("Ekstrak: ketenagakerjaan_kecamatan.csv")
    df = pd.read_csv(DATA_DIR / "ketenagakerjaan_kecamatan.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    log.info(f"  → {len(df)} baris, tahun: {sorted(df['tahun'].unique().tolist())}")
    return df
 
 
def extract_investasi_ringkasan() -> pd.DataFrame:
    log.info("Ekstrak: investasi_ringkasan_tahunan.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "investasi_ringkasan_tahunan.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    # Pastikan tipe integer bersih (data baru sudah integer, tapi safeguard)
    for col in ["pma_jumlah_proyek", "pmdn_jumlah_proyek", "total_jumlah_proyek"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)
    log.info(f"  → {len(df)} baris, tahun: {sorted(df['tahun'].unique().tolist())}")
    return df
 
 
def extract_investasi_sektor() -> pd.DataFrame:
    log.info("Ekstrak: investasi_sektor_clean.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "investasi_sektor_clean.csv")
    # triwulan_num sudah integer bersih di data baru
    if "triwulan_num" in df.columns:
        df["triwulan_num"] = pd.to_numeric(df["triwulan_num"], errors="coerce").fillna(0).astype(int)
    log.info(f"  → {len(df)} baris")
    return df
 
 
def extract_investasi_tren() -> None:
    """
    Tidak dipakai lagi sejak v5.
    investasi_tren.csv digantikan oleh investasi_sektor_clean.csv.
    transform_pma_pmdn_quarterly() kini menerima inv_sektor_df langsung.
    """
    return None


def extract_investasi_wilayah() -> pd.DataFrame:
    log.info("Ekstrak: investasi_wilayah_clean.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "investasi_wilayah_clean.csv")
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    # periode sudah "Triwulan II/III/IV" yang benar di data baru — tidak perlu str.replace lagi
    # triwulan_num sudah integer bersih — tidak ada NaN
    log.info(f"  → {len(df)} baris, kecamatan: {df['kecamatan'].nunique()}")
    return df
 
 
def extract_pdrb() -> pd.DataFrame:
    log.info("Ekstrak: pdrb.csv")
    df = pd.read_csv(DATA_DIR / "pdrb.csv")
    log.info(f"  → {len(df)} baris")
    return df
 
 
def extract_umkm() -> pd.DataFrame:
    log.info("Ekstrak: umkm_kecamatan.csv (besar, low_memory=False)")
    df = pd.read_csv(DATA_DIR / "umkm_kecamatan.csv", low_memory=False)
    df["kecamatan"] = df["kecamatan"].str.upper().str.strip()
    log.info(f"  → {len(df)} baris ({df['kecamatan'].nunique()} kecamatan)")
    log.info(f"  → Kolom: {list(df.columns)}")
    return df
 
 
def extract_pendidikan() -> pd.DataFrame:
    """
    Ekstrak data_peserta_didik_clean.csv — hasil wrangling pendidikan.
    Menggantikan pendidikan_kecamatan.csv (lama: multi-level header + index-based parsing).

    Keunggulan data baru:
    - Header 1 baris bersih, nama kolom eksplisit (tidak perlu .iloc hardcoded)
    - Kolom Kecamatan sudah dinormalisasi (tidak perlu KEC_NORM dict)
    - Nilai sudah integer bersih (tidak ada ambiguitas '31.22' = 31.220)
    - Kolom tambahan: Rasio_L_P, Jenjang_Dominan, Total_Pra_Sekolah, pct per jenjang
    """
    log.info("Ekstrak: data_peserta_didik_clean.csv (data wrangling baru)")
    df = pd.read_csv(DATA_DIR / "data_peserta_didik_clean.csv")

    # Kolom Kecamatan sudah dinormalisasi di data wrangling — tidak perlu KEC_NORM lagi
    df["kecamatan"] = df["Kecamatan"].str.upper().str.strip()

    # Rename ke nama yang konsisten dengan kode transform yang sudah ada
    col_map = {
        "Total_Jumlah":      "total",
        "SD_Jumlah":         "sd",
        "SMP_Jumlah":        "smp",
        "SMA_Jumlah":        "sma",
        "SMK_Jumlah":        "smk",
        "SLB_Jumlah":        "slb",
        "Tahun":             "tahun",
        # Kolom tambahan dari wrangling
        "TK_Jumlah":         "tk",
        "KB_Jumlah":         "kb",
        "Rasio_L_P":         "rasio_l_p",
        "Jenjang_Dominan":   "jenjang_dominan",
        "Total_Pra_Sekolah": "total_pra_sekolah",
        "SD_Pct":            "pct_sd",
        "SMP_Pct":           "pct_smp",
        "SMA_Pct":           "pct_sma",
        "SMK_Pct":           "pct_smk",
        "SLB_Pct":           "pct_slb",
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})

    # Pastikan kolom wajib ada
    for col in ["total", "sd", "smp", "sma", "smk", "slb", "tahun"]:
        if col not in df.columns:
            df[col] = 0

    # Tipe data: kolom integer
    for col in ["total", "sd", "smp", "sma", "smk", "slb", "tahun", "tk", "kb", "total_pra_sekolah"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    # Tipe data: kolom float/persen
    for col in ["rasio_l_p", "pct_sd", "pct_smp", "pct_sma", "pct_smk", "pct_slb"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").round(2)

    log.info(f"  -> {len(df)} baris, {df['kecamatan'].nunique()} kecamatan unik, "
             f"tahun: {sorted(df['tahun'].unique().tolist())}")
    return df
 
 
# ══════════════════════════════════════════════════════════════════════════
#  TRANSFORM — RINGKASAN (snapshot tahun terbaru per metrik)
# ══════════════════════════════════════════════════════════════════════════
 
# ── Konstanta tahun snapshot ─────────────────────────────────────────────
# Ubah nilai ini jika tahun referensi berubah.
# nib_tahunan: 2024 adalah tahun data terlengkap (12 bulan penuh).
# 2025 dan 2026 masih parsial sehingga nilainya lebih kecil — tidak representatif.
NIB_SUMMARY_YEAR = 2024   # tahun referensi NIB untuk kecamatan_summary & tabel analisis
INV_SUMMARY_YEAR = 2024   # tahun referensi investasi
EMP_SUMMARY_YEAR = 2023   # tahun referensi ketenagakerjaan (data 2024/2025 belum lengkap)

def transform_kecamatan_summary(
    nib_df, emp_df, inv_df, kemiskinan_df
) -> list[dict]:
    """Gabungkan semua sumber menjadi ringkasan per kecamatan (snapshot tahun referensi).

    CATATAN TAHUN REFERENSI:
    - NIB   → NIB_SUMMARY_YEAR (2024): tahun terlengkap (12 bln). 2025/2026 masih parsial.
    - Emp   → EMP_SUMMARY_YEAR (2023): data ketenagakerjaan 2023 paling lengkap.
    - Inv   → INV_SUMMARY_YEAR (2024): tahun terlengkap di investasi_ringkasan.
    - nib_growth di kecamatan_summary = growth 2023→2024 (from growth_pct_yoy field).

    Data ini menjadi sumber utama tabel analisis di dashboard.
    Pastikan NIB_SUMMARY_YEAR konsisten dengan asumsi di frontend.
    """
    log.info(f"Transform: ringkasan per kecamatan "
             f"(NIB={NIB_SUMMARY_YEAR}, Emp={EMP_SUMMARY_YEAR}, Inv={INV_SUMMARY_YEAR})")

    nib_snap = nib_df[nib_df["tahun"] == NIB_SUMMARY_YEAR].copy()
    emp_snap = emp_df[emp_df["tahun"] == EMP_SUMMARY_YEAR].copy()
    inv_snap = inv_df[inv_df["tahun"] == INV_SUMMARY_YEAR].copy()

    kecamatan_list = sorted(nib_snap["kecamatan"].unique().tolist())
    result = []

    for kec in kecamatan_list:
        n = nib_snap[nib_snap["kecamatan"] == kec]
        e = emp_snap[emp_snap["kecamatan"] == kec]
        i = inv_snap[inv_snap["kecamatan"] == kec]
        p = kemiskinan_df[kemiskinan_df["kecamatan"] == kec]

        def sv(df, col, default=0):
            if len(df) == 0 or col not in df.columns:
                return default
            val = df[col].iloc[0]
            return default if pd.isna(val) else val

        row = {
            "kecamatan": kec,
            # NIB — snapshot NIB_SUMMARY_YEAR
            "nib_total":    int(sv(n, "total_nib")),
            "nib_mikro":    int(sv(n, "banyaknya_jumlah_nib_usaha_mikro")),
            "nib_kecil":    int(sv(n, "banyaknya_jumlah_nib_usaha_kecil")),
            "nib_menengah": int(sv(n, "banyaknya_jumlah_nib_usaha_menengah")),
            "nib_besar":    int(sv(n, "banyaknya_jumlah_nib_usaha_besar")),
            # nib_growth = growth YoY di tahun NIB_SUMMARY_YEAR (vs tahun sebelumnya)
            "nib_growth": (
                round(float(sv(n, "growth_pct_yoy", None)), 1)
                if sv(n, "growth_pct_yoy", None) is not None else None
            ),
            # Ketenagakerjaan — snapshot EMP_SUMMARY_YEAR
            "tenaga_kerja_total": int(sv(e, "jumlah_total")),
            "bekerja":            int(sv(e, "total_bekerja")),
            "tidak_bekerja":      int(sv(e, "total_tidak_bekerja")),
            "pct_tidak_bekerja":  round(float(sv(e, "pct_tidak_bekerja")), 1),
            "sektor_formal":      int(sv(e, "total_sektor_formal")),
            "sektor_informal":    int(sv(e, "total_sektor_informal")),
            # Investasi — snapshot INV_SUMMARY_YEAR
            "investasi_miliar": round(float(sv(i, "total_investasi_miliar")), 2),
            "inv_proyek":  int(sv(i, "total_jumlah_proyek")),
            "pma_proyek":  int(sv(i, "pma_jumlah_proyek")),
            "pmdn_proyek": int(sv(i, "pmdn_jumlah_proyek")),
            "inv_growth": (
                round(float(sv(i, "growth_pct_yoy", None)), 1)
                if sv(i, "growth_pct_yoy", None) is not None else None
            ),
            # Kemiskinan — semua tahun + kolom analitik dari wrangling
            "kemiskinan_2023":       int(sv(p, "kemiskinan_2023")),
            "kemiskinan_2024":       int(sv(p, "kemiskinan_2024")),
            "kemiskinan_2025":       int(sv(p, "kemiskinan_2025")),
            "kemiskinan_delta_total":  int(sv(p, "delta_total", 0)),
            "kemiskinan_pct_total":    round(float(sv(p, "pct_perubahan_total", 0)), 1),
            "kemiskinan_tren":         str(sv(p, "tren", "-")),
            "kemiskinan_risiko":       str(sv(p, "risiko_2025", "-")),
        }
        result.append(row)

    log.info(f"  → {len(result)} kecamatan diproses")
    return result
 
 
# ══════════════════════════════════════════════════════════════════════════
#  TRANSFORM — DATA PER TAHUN (FIX FILTER DASHBOARD)
# ══════════════════════════════════════════════════════════════════════════
 
def transform_ketenagakerjaan_per_tahun(emp_df: pd.DataFrame) -> dict:
    """
    Data ketenagakerjaan per kecamatan per tahun.
    Format: { "2023": [...], "2024": [...], "2025": [...] }
    Digunakan dashboard saat filter tahun + kecamatan dipilih.
    """
    log.info("Transform: ketenagakerjaan per kecamatan per tahun")
 
    # Mapping nama kolom CSV → nama yang dipakai frontend
    COL_MAP = {
        "jumlah_total":          "tenaga_kerja_total",
        "total_bekerja":         "bekerja",
        "total_tidak_bekerja":   "tidak_bekerja",
        "pct_tidak_bekerja":     "pct_tidak_bekerja",
        "total_sektor_formal":   "sektor_formal",
        "total_sektor_informal": "sektor_informal",
    }
 
    result = {}
    tahun_list = sorted(emp_df["tahun"].dropna().unique().tolist())
 
    for tahun in tahun_list:
        rows = emp_df[emp_df["tahun"] == tahun].copy()
 
        records = []
        for _, row in rows.iterrows():
            rec = {"kecamatan": str(row["kecamatan"]).upper().strip(), "tahun": int(tahun)}
            for csv_col, fe_col in COL_MAP.items():
                if csv_col in row.index:
                    val = row[csv_col]
                    if pd.isna(val):
                        rec[fe_col] = 0
                    elif fe_col == "pct_tidak_bekerja":
                        rec[fe_col] = round(float(val), 1)
                    else:
                        rec[fe_col] = int(val)
                else:
                    rec[fe_col] = 0
            records.append(rec)
 
        result[str(int(tahun))] = records
        log.info(f"  → ketenagakerjaan {int(tahun)}: {len(records)} kecamatan")
 
    return result
 
 
def transform_investasi_per_tahun(inv_df: pd.DataFrame) -> dict:
    """
    Data investasi per kecamatan per tahun.
    Format: { "2023": [...], "2024": [...], "2025": [...] }
    Digunakan dashboard saat filter tahun + kecamatan dipilih.
    """
    log.info("Transform: investasi per kecamatan per tahun")
 
    COL_MAP = {
        "total_investasi_miliar": "investasi_miliar",
        "total_jumlah_proyek":    "inv_proyek",
        "pma_jumlah_proyek":      "pma_proyek",
        "pmdn_jumlah_proyek":     "pmdn_proyek",
        "pma_investasi_miliar":   "pma_miliar",
        "pmdn_investasi_miliar":  "pmdn_miliar",
        "growth_pct_yoy":         "inv_growth",
        "rasio_pma_pct":          "rasio_pma_pct",   # NEW: dari data wrangling baru
    }
 
    result = {}
    tahun_list = sorted(inv_df["tahun"].dropna().unique().tolist())
 
    for tahun in tahun_list:
        rows = inv_df[inv_df["tahun"] == tahun].copy()
 
        records = []
        for _, row in rows.iterrows():
            rec = {"kecamatan": str(row["kecamatan"]).upper().strip(), "tahun": int(tahun)}
            for csv_col, fe_col in COL_MAP.items():
                if csv_col in row.index:
                    val = row[csv_col]
                    if pd.isna(val):
                        rec[fe_col] = None if fe_col in ("inv_growth", "rasio_pma_pct") else 0
                    elif fe_col in ("investasi_miliar", "pma_miliar", "pmdn_miliar"):
                        rec[fe_col] = round(float(val), 2)
                    elif fe_col in ("inv_growth", "rasio_pma_pct"):
                        rec[fe_col] = round(float(val), 1)
                    else:
                        rec[fe_col] = int(val)
                else:
                    rec[fe_col] = None if fe_col in ("inv_growth", "rasio_pma_pct") else 0
            records.append(rec)
 
        result[str(int(tahun))] = records
        log.info(f"  → investasi {int(tahun)}: {len(records)} kecamatan")
 
    return result
 
 
# ══════════════════════════════════════════════════════════════════════════
#  TRANSFORM — TREN KOTA (agregat semua kecamatan)
# ══════════════════════════════════════════════════════════════════════════
 
def transform_tren_nib(nib_df: pd.DataFrame) -> list[dict]:
    """Agregat total NIB kota per tahun. Catatan: 2025/2026 nilainya lebih kecil
    karena data parsial (nib_tahunan.csv hanya berisi akumulasi per kecamatan,
    bukan 12 bulan penuh untuk tahun yang belum tutup buku)."""
    log.info("Transform: tren NIB per tahun")
    tren = nib_df.groupby("tahun")["total_nib"].sum().reset_index()
    return tren.rename(columns={"total_nib": "total"}).to_dict("records")


def transform_nib_per_tahun(nib_df: pd.DataFrame) -> dict:
    """Data NIB per kecamatan, dikelompokkan per tahun.
    Format: { "2023": [{kecamatan, total_nib, nib_mikro, ...}], "2024": [...], ... }

    Digunakan dashboard untuk:
    - Chart Top NIB saat user memilih tahun tertentu
    - Konsistensi antara chart dan tabel analisis
    - Filter kecamatan + tahun di halaman Analisis Data

    PENTING: Kolom 'growth_pct_yoy' di nib_tahunan.csv adalah growth vs tahun sebelumnya,
    sehingga 2023 selalu kosong (tidak ada pembanding). Growth di summary = growth tahun NIB_SUMMARY_YEAR.
    """
    log.info("Transform: NIB per kecamatan per tahun")
    result = {}
    tahun_list = sorted(nib_df["tahun"].dropna().unique().tolist())

    for tahun in tahun_list:
        rows = nib_df[nib_df["tahun"] == tahun].copy()
        records = []
        for _, row in rows.iterrows():
            growth_val = row.get("growth_pct_yoy", None)
            growth_clean = None
            if growth_val is not None and not pd.isna(growth_val):
                try:
                    growth_clean = round(float(growth_val), 1)
                except (ValueError, TypeError):
                    growth_clean = None
            records.append({
                "kecamatan":  str(row["kecamatan"]).upper().strip(),
                "tahun":      int(tahun),
                "total_nib":  int(row.get("total_nib", 0) or 0),
                "nib_mikro":  int(row.get("banyaknya_jumlah_nib_usaha_mikro", 0) or 0),
                "nib_kecil":  int(row.get("banyaknya_jumlah_nib_usaha_kecil", 0) or 0),
                "nib_menengah": int(row.get("banyaknya_jumlah_nib_usaha_menengah", 0) or 0),
                "nib_besar":  int(row.get("banyaknya_jumlah_nib_usaha_besar", 0) or 0),
                "nib_growth": growth_clean,
            })
        # Urutkan descending by total_nib agar frontend bisa langsung slice top-N
        records.sort(key=lambda x: x["total_nib"], reverse=True)
        result[str(int(tahun))] = records
        log.info(f"  → NIB {int(tahun)}: {len(records)} kecamatan")

    return result
 
 
def transform_tren_investasi(inv_df: pd.DataFrame) -> list[dict]:
    log.info("Transform: tren investasi per tahun")
    tren = inv_df.groupby("tahun").agg(
        total_miliar=("total_investasi_miliar", "sum"),
        pma_miliar=("pma_investasi_miliar", "sum"),
        pmdn_miliar=("pmdn_investasi_miliar", "sum"),
    ).reset_index()
    tren["total_miliar"] = tren["total_miliar"].round(2)
    tren["pma_miliar"]   = tren["pma_miliar"].round(2)
    tren["pmdn_miliar"]  = tren["pmdn_miliar"].round(2)
    return tren.to_dict("records")
 
 
def transform_tren_ketenagakerjaan(emp_df: pd.DataFrame) -> list[dict]:
    log.info("Transform: tren ketenagakerjaan per tahun")
    tren = (
        emp_df.groupby("tahun")[["total_bekerja", "total_tidak_bekerja"]]
        .sum()
        .reset_index()
    )
    return tren.to_dict("records")
 
 
def transform_tren_kemiskinan(kemiskinan_df: pd.DataFrame) -> list[dict]:
    """Agregat total kemiskinan kota per tahun dari kemiskinan_wide.csv.
    Kolom sudah di-rename ke kemiskinan_2023/2024/2025 di extract_kemiskinan().
    Sertakan juga delta dan pct agregat kota.
    """
    log.info("Transform: tren kemiskinan per tahun")
    result = []
    for yr in [2023, 2024, 2025]:
        col = f"kemiskinan_{yr}"
        if col in kemiskinan_df.columns:
            total = int(kemiskinan_df[col].sum())
            entry = {"tahun": yr, "total": total}
            # Tambahkan delta agregat kota jika tersedia
            if yr == 2024 and "delta_2023_2024" in kemiskinan_df.columns:
                entry["delta"] = int(kemiskinan_df["delta_2023_2024"].sum())
            elif yr == 2025 and "delta_2024_2025" in kemiskinan_df.columns:
                entry["delta"] = int(kemiskinan_df["delta_2024_2025"].sum())
            result.append(entry)
    return result
 
 
def transform_investasi_sektor(inv_sektor_df: pd.DataFrame, tahun=2024) -> list[dict]:
    """Investasi per sektor untuk tahun tertentu (dipakai sebagai default 2024)."""
    log.info(f"Transform: investasi per sektor tahun {tahun}")
    df = inv_sektor_df[inv_sektor_df["tahun"] == tahun].copy()
    agg_dict = {"investasi_miliar": "sum", "jumlah_proyek": "sum"}
    if "total_tenaga_kerja" in df.columns:
        agg_dict["total_tenaga_kerja"] = "sum"
    agg = (
        df.groupby("sektor")
        .agg(agg_dict)
        .reset_index()
        .sort_values("investasi_miliar", ascending=False)
        .head(10)
    )
    agg["investasi_miliar"] = agg["investasi_miliar"].round(2)
    return agg.to_dict("records")


def transform_investasi_sektor_all_tahun(inv_sektor_df: pd.DataFrame) -> dict:
    """Investasi per sektor untuk semua tahun yang tersedia.
    Format: { "2023": [...top10...], "2024": [...], "2025": [...] }
    Digunakan dashboard saat user memilih tahun berbeda di filter investasi sektor.
    """
    log.info("Transform: investasi per sektor semua tahun")
    result = {}
    tahun_list = sorted(inv_sektor_df["tahun"].dropna().unique().tolist())
    agg_dict = {"investasi_miliar": "sum", "jumlah_proyek": "sum"}
    if "total_tenaga_kerja" in inv_sektor_df.columns:
        agg_dict["total_tenaga_kerja"] = "sum"
    for tahun in tahun_list:
        df = inv_sektor_df[inv_sektor_df["tahun"] == tahun].copy()
        if df.empty:
            continue
        agg = (
            df.groupby("sektor")
            .agg(agg_dict)
            .reset_index()
            .sort_values("investasi_miliar", ascending=False)
            .head(10)
        )
        agg["investasi_miliar"] = agg["investasi_miliar"].round(2)
        result[str(int(tahun))] = agg.to_dict("records")
        log.info(f"  → investasi_sektor {int(tahun)}: {len(agg)} sektor")
    return result
 
 
def transform_pdrb(pdrb_df: pd.DataFrame) -> list[dict]:
    """Kembalikan SEMUA tahun PDRB (bukan hanya terbaru),
    diurutkan per-tahun descending by nilai agar filter tahun di frontend bekerja."""
    log.info("Transform: PDRB per lapangan usaha (semua tahun)")
    df = pdrb_df.copy()
    df.columns = [c.strip() for c in df.columns]
    df = df.rename(columns={
        "Lapangan_Usaha": "lapangan_usaha",
        "Tahun": "tahun",
        "Nilai_PDRB_Miliar": "nilai_miliar"
    })
    # Urutkan: tahun desc, nilai desc agar tiap tahun sudah terurut besar-kecil
    df = df.sort_values(["tahun", "nilai_miliar"], ascending=[False, False])
    tahun_list = sorted(df["tahun"].unique().tolist(), reverse=True)
    log.info(f"  -> {len(df)} record, tahun: {tahun_list}")
    return df.to_dict("records")
 
 
def transform_nib_skala(nib_df: pd.DataFrame) -> list[dict]:
    log.info("Transform: NIB per skala usaha (Kecamatan + Tahun untuk Filter Dinamis)")
    
    # Kelompokkan data dari nib_tahunan.csv berdasarkan kecamatan dan tahun
    df_grouped = nib_df.groupby(["kecamatan", "tahun"], as_index=False)[[
        "banyaknya_jumlah_nib_usaha_mikro",
        "banyaknya_jumlah_nib_usaha_kecil",
        "banyaknya_jumlah_nib_usaha_menengah",
        "banyaknya_jumlah_nib_usaha_besar"
    ]].sum()
    
    result = []
    for _, row in df_grouped.iterrows():
        result.append({
            "kecamatan": str(row["kecamatan"]).upper().strip(),
            "tahun":     int(row["tahun"]),
            "mikro":     int(row["banyaknya_jumlah_nib_usaha_mikro"]),
            "kecil":     int(row["banyaknya_jumlah_nib_usaha_kecil"]),
            "menengah":  int(row["banyaknya_jumlah_nib_usaha_menengah"]),
            "besar":     int(row["banyaknya_jumlah_nib_usaha_besar"])
        })
        
    return result
 
def transform_nib_bulanan(df_bulanan: pd.DataFrame) -> list[dict]:
    """
    Transform data bulanan dari nib_wide.csv untuk chart tren NIB bulanan per kecamatan.
    Menyertakan kolom kuartal dan growth MoM (tersedia di data wrangling baru).
    """
    log.info("Transform: NIB Bulanan per Kecamatan dan Tahun (dari nib_wide)")

    df_sorted = df_bulanan.sort_values(by=["kecamatan", "tahun", "bulan_num"])

    result = []
    for _, row in df_sorted.iterrows():
        growth_mom = row.get("growth_pct_mom", None)
        growth_mom_clean = None
        if growth_mom is not None and not pd.isna(growth_mom):
            try:
                growth_mom_clean = round(float(growth_mom), 1)
            except (ValueError, TypeError):
                growth_mom_clean = None

        result.append({
            "kecamatan":      str(row["kecamatan"]).upper().strip(),
            "tahun":          int(row["tahun"]),
            "bulan_num":      int(row["bulan_num"]),
            "bulan":          str(row["periode"]),
            "kuartal":        str(row.get("kuartal", "")),
            "total_nib":      int(row["total_nib"]),
            "nib_mikro":      int(row.get("banyaknya_jumlah_nib_usaha_mikro", 0) or 0),
            "nib_kecil":      int(row.get("banyaknya_jumlah_nib_usaha_kecil", 0) or 0),
            "nib_menengah":   int(row.get("banyaknya_jumlah_nib_usaha_menengah", 0) or 0),
            "nib_besar":      int(row.get("banyaknya_jumlah_nib_usaha_besar", 0) or 0),
            "growth_pct_mom": growth_mom_clean,
        })
    return result

def transform_investasi_kec_triwulan(inv_wil_df: pd.DataFrame) -> dict:
    """
    Data investasi per kecamatan per triwulan per tahun.
    Format: {
      "ASEM ROWO": {
        "2023": {"Triwulan I": 111.27, "Triwulan II": 148.36, ...},
        "2024": {...},
        ...
      }, ...
    }
    Dipakai oleh area chart filter kecamatan di halaman analisis.
    """
    log.info("Transform: investasi per kecamatan per triwulan")
    df = inv_wil_df.copy()
    QUARTERS = ["Triwulan I", "Triwulan II", "Triwulan III", "Triwulan IV"]
    result = {}
    for kec in sorted(df["kecamatan"].unique()):
        kdf = df[df["kecamatan"] == kec]
        result[kec] = {}
        for yr in sorted(kdf["tahun"].unique()):
            ydf = kdf[kdf["tahun"] == yr]
            result[kec][str(int(yr))] = {}
            for q in QUARTERS:
                row = ydf[ydf["periode"] == q]
                val = float(row["total_investasi_miliar"].values[0]) if len(row) > 0 else 0.0
                result[kec][str(int(yr))][q] = round(val, 2)
    log.info(f"  → {len(result)} kecamatan")
    return result


def transform_pma_pmdn_quarterly(inv_sektor_df: pd.DataFrame) -> dict:
    """
    Agregat PMA vs PMDN per kuartal dari investasi_sektor_clean.csv.
    Menggantikan investasi_tren.csv (v5): kolom jenis/periode/triwulan_num/tahun
    sudah tersedia di sektor_clean, tinggal di-groupby dan sum investasi_miliar.
    """
    log.info("Transform: PMA vs PMDN per kuartal (dari investasi_sektor_clean)")
    df = inv_sektor_df.copy()
    # Agregat per jenis + triwulan (sum semua sektor)
    grp = (
        df.groupby(["jenis", "tahun", "triwulan_num", "periode"], as_index=False)
        ["investasi_miliar"].sum()
    )
    grp["label"] = grp["periode"].str.strip() + " " + grp["tahun"].astype(str)
    pma  = grp[grp["jenis"] == "PMA"].sort_values(["tahun", "triwulan_num"])
    pmdn = grp[grp["jenis"] == "PMDN"].sort_values(["tahun", "triwulan_num"])
    return {
        "labels": pma["label"].tolist(),
        "pma":    pma["investasi_miliar"].round(2).tolist(),
        "pmdn":   pmdn["investasi_miliar"].round(2).tolist(),
    }
 
 
def transform_umkm_sektor(umkm_df: pd.DataFrame) -> list[dict]:
    log.info("Transform: UMKM per sektor (2024)")
    df = umkm_df[umkm_df["tahun"] == 2024].copy()

    # Deteksi otomatis nama kolom sektor (case-insensitive, toleran variasi nama)
    sektor_col = None
    candidates = ["sektor", "jenis_produk_kategori", "sektor_usaha", "bidang_usaha", "bidang", "kategori_usaha", "kategori"]
    col_lower = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        if cand in col_lower:
            sektor_col = col_lower[cand]
            break

    if sektor_col is None:
        log.warning(f"  ⚠ Kolom sektor tidak ditemukan. Kolom tersedia: {list(df.columns)}")
        log.warning("  → Lewati transform_umkm_sektor, kembalikan list kosong")
        return []

    if sektor_col != "sektor":
        log.info(f"  → Kolom sektor ditemukan sebagai '{sektor_col}', di-rename ke 'sektor'")
        df = df.rename(columns={sektor_col: "sektor"})

    df["sektor"] = df["sektor"].replace("-", "Lainnya").fillna("Lainnya")
    agg = (
        df.groupby("sektor")
        .size()
        .reset_index(name="jumlah")
        .sort_values("jumlah", ascending=False)
        .head(10)
    )
    log.info(f"  → {len(agg)} sektor ditemukan")
    return agg.to_dict("records")
 
 
def transform_pendidikan_tren(pend_df: pd.DataFrame) -> list[dict]:
    log.info("Transform: tren pendidikan per tahun")
    grp = pend_df.groupby("tahun")["total"].sum().reset_index()
    grp.columns = ["tahun", "total_siswa"]
    return grp.to_dict("records")


def transform_pendidikan_kecamatan(pend_df: pd.DataFrame) -> list[dict]:
    """
    Output pendidikan per kecamatan per tahun ke JSON bundle.
    Menyertakan kolom dasar + kolom tambahan dari data wrangling jika tersedia.
    Kolom yang tidak ada di DataFrame lama tetap kompatibel (tidak error).
    """
    log.info("Transform: pendidikan per kecamatan")

    # Kolom wajib (kompatibel dengan data lama maupun baru)
    base_cols = ["kecamatan", "tahun", "total", "sd", "smp", "sma", "smk", "slb"]
    # Kolom tambahan dari data wrangling baru
    extra_cols = ["tk", "kb", "total_pra_sekolah", "rasio_l_p",
                  "jenjang_dominan", "pct_sd", "pct_smp", "pct_sma", "pct_smk", "pct_slb"]

    keep = [c for c in base_cols + extra_cols if c in pend_df.columns]
    df_out = pend_df[keep].copy()

    log.info(f"  -> {len(df_out)} baris, kolom: {keep}")
    return df_out.to_dict("records")
 
 
# ══════════════════════════════════════════════════════════════════════════
#  UTIL
# ══════════════════════════════════════════════════════════════════════════
 
def clean_nan(obj):
    """Rekursif ganti NaN/inf dengan None (JSON-safe)."""
    if isinstance(obj, float):
        if np.isnan(obj) or np.isinf(obj):
            return None
    if isinstance(obj, dict):
        return {k: clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_nan(i) for i in obj]
    return obj
 
 
# ══════════════════════════════════════════════════════════════════════════
#  LOAD
# ══════════════════════════════════════════════════════════════════════════
 
def load_to_json(data: dict) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    size_kb = OUTPUT_FILE.stat().st_size / 1024
    log.info(f"Load: {OUTPUT_FILE}  ({size_kb:.1f} KB)")
 
 
# ══════════════════════════════════════════════════════════════════════════
#  MAIN PIPELINE
# ══════════════════════════════════════════════════════════════════════════
 
def run_pipeline():
    log.info("=" * 60)
    log.info("SIET ETL Pipeline v3 — Mulai")
    log.info("=" * 60)
 
    # ── EXTRACT ──────────────────────────────────────────────────────────
    kemiskinan_df  = extract_kemiskinan()
    nib_wide_df    = extract_nib_wide()           # menggantikan nib_bulanan.csv (lama)
    nib_long_df    = extract_nib_long()           # format tidy, siap pakai jika dibutuhkan
    nib_tahunan_df = aggregate_nib_tahunan(nib_wide_df)   # dihitung dari nib_wide (bukan CSV lama)
    emp_df         = extract_ketenagakerjaan()
    inv_ring_df    = extract_investasi_ringkasan()
    inv_sektor_df  = extract_investasi_sektor()
    # inv_tren_df tidak dipakai lagi sejak v5 (digantikan inv_sektor_df)
    inv_wil_df     = extract_investasi_wilayah()
    pdrb_df        = extract_pdrb()
    umkm_df        = extract_umkm()
    pend_df        = extract_pendidikan()
 
    # ── TRANSFORM — snapshot ─────────────────────────────────────────────
    kec_summary  = transform_kecamatan_summary(nib_tahunan_df, emp_df, inv_ring_df, kemiskinan_df)
    tren_nib     = transform_tren_nib(nib_tahunan_df)
    tren_inv     = transform_tren_investasi(inv_ring_df)
    tren_emp     = transform_tren_ketenagakerjaan(emp_df)
    tren_miskin  = transform_tren_kemiskinan(kemiskinan_df)
    inv_sektor   = transform_investasi_sektor(inv_sektor_df, tahun=INV_SUMMARY_YEAR)
    pdrb_data    = transform_pdrb(pdrb_df)
    nib_skala    = transform_nib_skala(nib_tahunan_df)
    pma_pmdn_q   = transform_pma_pmdn_quarterly(inv_sektor_df)
    inv_kec_triwulan = transform_investasi_kec_triwulan(inv_wil_df)
    umkm_sektor  = transform_umkm_sektor(umkm_df)
    tren_pend    = transform_pendidikan_tren(pend_df)
    pend_kec     = transform_pendidikan_kecamatan(pend_df)
    nib_bulanan_detail = transform_nib_bulanan(nib_wide_df)

    # ── TRANSFORM — per tahun (untuk filter dinamis dashboard) ───────────
    nib_per_tahun = transform_nib_per_tahun(nib_tahunan_df)        # NEW: chart Top NIB per tahun
    emp_per_tahun = transform_ketenagakerjaan_per_tahun(emp_df)
    inv_per_tahun = transform_investasi_per_tahun(inv_ring_df)
    inv_sektor_all = transform_investasi_sektor_all_tahun(inv_sektor_df)  # NEW: sektor per tahun
 
    # ── BUNDLE ───────────────────────────────────────────────────────────
    # Catat tahun referensi di meta agar mudah di-audit tanpa buka kode
    bundle = {
        "meta": {
            "sumber":        "Open Data Surabaya & Dinkominfo Kota Surabaya",
            "diproses_oleh": "Intan Ayu Lestari — NIM 23031554051",
            "pipeline":      "SIET ETL v3.0",
            "tahun_referensi": {
                "nib_summary":  NIB_SUMMARY_YEAR,
                "inv_summary":  INV_SUMMARY_YEAR,
                "emp_summary":  EMP_SUMMARY_YEAR,
            },
        },
        # ── Snapshot ringkasan per kecamatan (sumber utama tabel analisis) ──
        # nib_total, nib_growth, investasi_miliar, dll = data tahun referensi di atas
        "kecamatan_summary":       kec_summary,

        # ── Tren agregat kota (grafik tren) ──────────────────────────────
        "tren_nib":                tren_nib,
        "tren_investasi":          tren_inv,
        "tren_ketenagakerjaan":    tren_emp,
        "tren_kemiskinan":         tren_miskin,

        # ── Detail per kecamatan per tahun (filter dinamis dashboard) ────
        # Digunakan saat user memilih tahun tertentu di filter Analisis Data
        "nib_per_tahun":             nib_per_tahun,       # { "2023": [...], "2024": [...], ... }
        "ketenagakerjaan_per_tahun": emp_per_tahun,
        "investasi_per_tahun":       inv_per_tahun,

        # ── Breakdown sektor & komposisi ─────────────────────────────────
        f"investasi_sektor_{INV_SUMMARY_YEAR}": inv_sektor,   # default tahun (backward compat)
        "investasi_sektor_all":    inv_sektor_all,             # semua tahun untuk filter
        "pdrb":                    pdrb_data,
        "nib_skala_2024":          nib_skala,
        "pma_pmdn_quarterly":      pma_pmdn_q,
        "investasi_kec_triwulan":   inv_kec_triwulan,
        "umkm_sektor_2024":        umkm_sektor,
        "tren_pendidikan":         tren_pend,
        "pendidikan_kecamatan":    pend_kec,
        "nib_bulanan_detail":      nib_bulanan_detail,
    }
 
    bundle = clean_nan(bundle)
 
    # ── LOAD ─────────────────────────────────────────────────────────────
    load_to_json(bundle)
 
    # ── RINGKASAN ─────────────────────────────────────────────────────────
    log.info("=" * 60)
    log.info("ETL Pipeline v3 selesai ✓")
    log.info(f"Output : {OUTPUT_FILE}")
    log.info(f"Keys   : {list(bundle.keys())}")
    log.info(f"Kec    : {len(kec_summary)} kecamatan")
    log.info(f"NIB/thn: {list(nib_per_tahun.keys())}")
    log.info(f"Emp/thn: {list(emp_per_tahun.keys())}")
    log.info(f"Inv/thn: {list(inv_per_tahun.keys())}")
    log.info(f"InvSek : {list(inv_sektor_all.keys())}")
    log.info(f"Ref    : NIB={NIB_SUMMARY_YEAR}, Emp={EMP_SUMMARY_YEAR}, Inv={INV_SUMMARY_YEAR}")
    log.info("=" * 60)
 
 
if __name__ == "__main__":
    run_pipeline()