"""
SIET Surabaya v5 — AI Analysis Engine
======================================
Menghasilkan justifikasi status kecamatan dan analisis
aspirasi publik menggunakan Gemini / OpenAI API.

Jika API key tidak tersedia, gunakan analisis deterministik berbasis data.
"""

import os, json, logging
log = logging.getLogger("SIET-AI")

# ── Cek ketersediaan API ────────────────────────────────────────────────
# Baca dari environment variable GEMINI_API_KEY, fallback ke hardcode jika env tidak di-set
GEMINI_KEY  = os.environ.get("GEMINI_API_KEY", "")
OPENAI_KEY  = os.environ.get("OPENAI_API_KEY", "")
AI_PROVIDER = "gemini" if GEMINI_KEY else ("openai" if OPENAI_KEY else "local")


def call_gemini(prompt: str, max_tokens: int = 600):
    """Return (text, error_msg). text='' jika gagal."""
    try:
        import google.generativeai as genai
        genai.configure(api_key=GEMINI_KEY)
        model = genai.GenerativeModel("gemini-2.5-flash")
        resp = model.generate_content(prompt)
        text = resp.text.strip() if resp.text else ""
        if not text:
            return "", "Gemini mengembalikan respons kosong"
        return text, ""
    except ImportError:
        msg = "Library google-generativeai belum diinstall"
        log.error(msg)
        return "", msg
    except Exception as e:
        msg = f"Gemini API error: {type(e).__name__}: {e}"
        log.warning(msg)
        return "", msg


def call_openai(prompt: str, max_tokens: int = 600):
    """Return (text, error_msg). text='' jika gagal."""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=OPENAI_KEY)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role":"user","content":prompt}],
            max_tokens=max_tokens,
            temperature=0.7,
        )
        text = resp.choices[0].message.content.strip()
        return text, ""
    except ImportError:
        msg = "Library openai belum diinstall"
        log.error(msg)
        return "", msg
    except Exception as e:
        msg = f"OpenAI API error: {type(e).__name__}: {e}"
        log.warning(msg)
        return "", msg


def call_ai(prompt: str, max_tokens: int = 600):
    """Return (text, error_msg)."""
    if AI_PROVIDER == "gemini":
        return call_gemini(prompt, max_tokens)
    elif AI_PROVIDER == "openai":
        return call_openai(prompt, max_tokens)
    else:
        return "", f"AI_PROVIDER='{AI_PROVIDER}' — tidak ada API key terkonfigurasi"


# ── Prompt templates ──────────────────────────────────────────────────

def prompt_justifikasi_kecamatan(k: dict, status: str) -> str:
    trend = "menurun (positif)" if k["kemiskinan_2025"] < k["kemiskinan_2023"] else "meningkat (perlu perhatian)"
    return f"""Kamu adalah analis ekonomi perkotaan Surabaya yang bekerja untuk Dinkominfo Kota Surabaya.
Berikan justifikasi status ekonomi kecamatan berdasarkan data aktual berikut.

DATA KECAMATAN: {k['kecamatan']}
- NIB UMKM 2024: {k['nib_total']:,} unit | Growth: {k.get('nib_growth','N/A')}%
- Tingkat Pengangguran: {k['pct_tidak_bekerja']}%
- Tenaga Kerja Formal: {k['sektor_formal']:,} | Informal: {k['sektor_informal']:,}
- KK Miskin 2023: {k['kemiskinan_2023']:,} | 2024: {k['kemiskinan_2024']:,} | 2025: {k['kemiskinan_2025']:,}
- Tren Kemiskinan: {trend}
- Investasi: Rp{k['investasi_miliar']:.1f} Miliar | Proyek PMA: {k['pma_proyek']} | PMDN: {k['pmdn_proyek']}

STATUS AKHIR: {status}

Tugas kamu:
1. Jelaskan dengan spesifik MENGAPA kecamatan ini mendapat status "{status}" — hubungkan antar indikator
2. Identifikasi kekuatan dan kelemahan utama kecamatan ini
3. Berikan 3-4 rekomendasi kebijakan yang KONKRET dan BERBEDA untuk kecamatan ini (bukan generik)

Format output:
**JUSTIFIKASI:** [2-3 paragraf analisis spesifik]
**KEKUATAN:** [bullet points]
**KELEMAHAN:** [bullet points]  
**REKOMENDASI:** [3-4 poin spesifik dengan target yang jelas]

Gunakan bahasa Indonesia formal. Fokus pada konteks Kota Surabaya 2023-2025."""


def prompt_analisis_sentimen_berita(berita_list: list) -> str:
    sample = berita_list[:6]
    headlines = "\n".join([f"- [{b['sentimen'].upper()}] {b['judul']} ({b['sumber']}, {b['tanggal']})" for b in sample])
    pos = sum(1 for b in berita_list if b['sentimen']=='positif')
    neg = sum(1 for b in berita_list if b['sentimen']=='negatif')
    return f"""Kamu adalah analis media untuk Dinkominfo Kota Surabaya.
Analisis tren pemberitaan ekonomi Surabaya dari data berikut:

STATISTIK: {len(berita_list)} berita | Positif: {pos} | Negatif: {neg} | Netral: {len(berita_list)-pos-neg}

HEADLINE TERKINI:
{headlines}

Berikan analisis ringkas (3-4 paragraf) mencakup:
1. Tren sentimen dominan dan penyebabnya
2. Sektor ekonomi yang paling banyak diberitakan (positif/negatif)  
3. Isu-isu utama yang perlu mendapat perhatian Pemkot Surabaya
4. Rekomendasi komunikasi publik untuk Dinkominfo

Gunakan bahasa Indonesia formal, maksimal 350 kata."""


def prompt_analisis_sentimen_sosmed(sosmed_list: list) -> str:
    sample = sosmed_list[:6]
    posts = "\n".join([f"- [{b['sentimen'].upper()}|{b['kategori']}] {b['konten'][:100]}... ({b['platform']})" for b in sample])
    neg = sum(1 for b in sosmed_list if b['sentimen']=='negatif')
    return f"""Kamu adalah analis media sosial untuk Dinkominfo Kota Surabaya.
Analisis aspirasi warga Surabaya di media sosial dari data berikut:

STATISTIK: {len(sosmed_list)} post | Negatif (keluhan): {neg} | Positif: {len(sosmed_list)-neg}

SAMPLE KONTEN:
{posts}

Berikan analisis (3-4 paragraf) mencakup:
1. Keluhan utama warga Surabaya yang perlu ditindaklanjuti
2. Sentimen dominan per kategori (UMKM, ketenagakerjaan, kemiskinan, investasi)
3. Kecamatan/wilayah yang paling banyak disebutkan dalam keluhan
4. Rekomendasi respons kebijakan yang cepat dan tepat sasaran

Gunakan bahasa Indonesia formal, maksimal 300 kata."""


# ── Analisis deterministik (fallback tanpa API) ────────────────────────

def _status_score(k: dict) -> tuple:
    """Hitung skor status dan komponen penilaiannya (termasuk pendidikan & multi-tahun)."""
    score = 0
    komponen = {}

    # NIB growth — gunakan data multi-tahun terbaru jika tersedia
    nib_thn = k.get('_nib_per_tahun', {})
    if nib_thn:
        latest_thn = max(nib_thn.keys())
        g = nib_thn[latest_thn].get('growth_pct_yoy') or k.get('nib_growth', 0) or 0
    else:
        g = k.get('nib_growth', 0) or 0
    if g > 20: score += 2; komponen['nib_growth'] = f"+{g:.1f}% (sangat baik +2)"
    elif g > 0: score += 1; komponen['nib_growth'] = f"+{g:.1f}% (positif +1)"
    elif g < 0: score -= 1; komponen['nib_growth'] = f"{g:.1f}% (negatif -1)"
    else: komponen['nib_growth'] = "0% (stagnan 0)"

    # Pengangguran — gunakan data terbaru dari multi-tahun jika tersedia
    emp_thn = k.get('_emp_per_tahun', {})
    if emp_thn:
        latest_thn = max(emp_thn.keys())
        p = emp_thn[latest_thn].get('pct_tidak_bekerja') or k.get('pct_tidak_bekerja', 0)
    else:
        p = k.get('pct_tidak_bekerja', 0)
    if p < 3: score += 2; komponen['pengangguran'] = f"{p}% (sangat rendah +2)"
    elif p < 5: score += 1; komponen['pengangguran'] = f"{p}% (rendah +1)"
    elif p < 7: score -= 1; komponen['pengangguran'] = f"{p}% (sedang tinggi -1)"
    else: score -= 2; komponen['pengangguran'] = f"{p}% (tinggi -2)"

    # KK Miskin 2025
    m = k.get('kemiskinan_2025', 0)
    if m < 300: score += 2; komponen['kemiskinan'] = f"{m:,} KK (sangat rendah +2)"
    elif m < 1500: score += 1; komponen['kemiskinan'] = f"{m:,} KK (rendah +1)"
    elif m < 4000: score -= 1; komponen['kemiskinan'] = f"{m:,} KK (sedang tinggi -1)"
    else: score -= 2; komponen['kemiskinan'] = f"{m:,} KK (tinggi -2)"

    # Tren kemiskinan
    m23 = k.get('kemiskinan_2023', 0); m25 = k.get('kemiskinan_2025', 0)
    if m25 < m23 * 0.7: score += 2; komponen['tren_miskin'] = f"↓ turun {int((1-m25/max(m23,1))*100)}% (sangat baik +2)"
    elif m25 < m23: score += 1; komponen['tren_miskin'] = "↓ menurun (positif +1)"
    else: score -= 1; komponen['tren_miskin'] = "↑ meningkat (perlu perhatian -1)"

    # Investasi — gunakan data terbaru dari multi-tahun jika tersedia
    inv_thn = k.get('_inv_per_tahun', {})
    if inv_thn:
        latest_thn = max(inv_thn.keys())
        inv = inv_thn[latest_thn].get('investasi_miliar') or k.get('investasi_miliar', 0)
    else:
        inv = k.get('investasi_miliar', 0)
    if inv > 1000: score += 2; komponen['investasi'] = f"Rp{inv:.0f}M (tinggi +2)"
    elif inv > 300: score += 1; komponen['investasi'] = f"Rp{inv:.0f}M (sedang +1)"
    else: komponen['investasi'] = f"Rp{inv:.0f}M (rendah 0)"

    # Pendidikan — jumlah siswa aktif sebagai proxy kualitas SDM lokal
    pend = k.get('_pendidikan', [])
    if pend:
        total_siswa = sum(p.get('total', 0) for p in pend)
        if total_siswa > 15000: score += 1; komponen['pendidikan'] = f"{total_siswa:,} siswa (tinggi +1)"
        elif total_siswa > 5000: komponen['pendidikan'] = f"{total_siswa:,} siswa (sedang 0)"
        else: score -= 1; komponen['pendidikan'] = f"{total_siswa:,} siswa (rendah -1)"
    else:
        komponen['pendidikan'] = "data tidak tersedia (0)"

    return score, komponen


def _build_nib_tren_html(k: dict) -> str:
    nib_thn = k.get('_nib_per_tahun', {})
    if not nib_thn:
        g = k.get('nib_growth', 0) or 0
        return (f"NIB UMKM terdaftar: <strong>{k['nib_total']:,} unit</strong> "
                f"(growth: <strong>{'+'if g>=0 else ''}{g:.1f}%</strong> YoY — data referensi 2024).")
    lines = []
    for thn in sorted(nib_thn.keys()):
        r = nib_thn[thn]
        total = r.get('total_nib') or (
            (r.get('mikro', 0) or 0) + (r.get('kecil', 0) or 0) +
            (r.get('menengah', 0) or 0) + (r.get('besar', 0) or 0))
        g_val = r.get('growth_pct_yoy')
        g_str = (f" | Growth: <strong>{'+'if (g_val or 0)>=0 else ''}{g_val:.1f}%</strong>"
                 if g_val is not None else "")
        lines.append(f"&nbsp;&nbsp;• <strong>{thn}</strong>: {total:,} unit{g_str}")
    return "<strong>Tren NIB UMKM:</strong><br>" + "<br>".join(lines)


def _build_emp_tren_html(k: dict) -> str:
    emp_thn = k.get('_emp_per_tahun', {})
    if not emp_thn:
        return (f"Ketenagakerjaan (2023): pengangguran <strong>{k.get('pct_tidak_bekerja',0)}%</strong> "
                f"| Formal: {k.get('sektor_formal',0):,} KK.")
    lines = []
    for thn in sorted(emp_thn.keys()):
        r = emp_thn[thn]
        pct = r.get('pct_tidak_bekerja', 0)
        formal = r.get('sektor_formal', 0)
        total = r.get('tenaga_kerja_total', 0)
        lines.append(f"&nbsp;&nbsp;• <strong>{thn}</strong>: Pengangguran <strong>{pct}%</strong>"
                     f" | Formal: {formal:,} dari {total:,} KK")
    return "<strong>Tren Ketenagakerjaan:</strong><br>" + "<br>".join(lines)


def _build_inv_tren_html(k: dict) -> str:
    inv_thn = k.get('_inv_per_tahun', {})
    fmtM = lambda n: f"Rp{n:.0f}M" if (n or 0) < 1000 else f"Rp{(n or 0)/1000:.1f}T"
    if not inv_thn:
        return (f"Investasi (2024): <strong>{fmtM(k.get('investasi_miliar',0))}</strong> "
                f"| PMA: {k.get('pma_proyek',0)} proyek | PMDN: {k.get('pmdn_proyek',0)} proyek.")
    lines = []
    for thn in sorted(inv_thn.keys()):
        r = inv_thn[thn]
        inv = r.get('investasi_miliar', 0) or 0
        pma = r.get('pma_proyek', 0) or 0
        pmdn = r.get('pmdn_proyek', 0) or 0
        g_val = r.get('inv_growth')
        g_str = (f" | Growth: {'+'if (g_val or 0)>=0 else ''}{g_val:.1f}%"
                 if g_val is not None else "")
        lines.append(f"&nbsp;&nbsp;• <strong>{thn}</strong>: {fmtM(inv)}"
                     f" (PMA: {pma} proyek | PMDN: {pmdn}{g_str})")
    return "<strong>Tren Investasi:</strong><br>" + "<br>".join(lines)


def _build_pend_html(k: dict) -> str:
    pend = k.get('_pendidikan', [])
    if not pend:
        return ""
    total = sum(p.get('total', 0) for p in pend)
    sd  = sum(p.get('sd', 0) for p in pend)
    smp = sum(p.get('smp', 0) for p in pend)
    sma = sum(p.get('sma', 0) for p in pend)
    smk = sum(p.get('smk', 0) for p in pend)
    return (f"<strong>Pendidikan:</strong> {total:,} siswa aktif "
            f"(SD: {sd:,} | SMP: {smp:,} | SMA: {sma:,} | SMK: {smk:,}).")


def justifikasi_lokal(k: dict) -> dict:
    """Justifikasi berbasis aturan — kontekstual per kecamatan, multi-tahun + pendidikan."""
    score, komp = _status_score(k)
    fmt  = lambda n: f"{n:,}"
    fmtM = lambda n: f"Rp{n:.0f}M" if (n or 0) < 1000 else f"Rp{(n or 0)/1000:.1f}T"
    g = k.get('nib_growth', 0) or 0
    trend_miskin = ("menurun signifikan" if k['kemiskinan_2025'] < k['kemiskinan_2023'] * 0.8
                    else ("menurun" if k['kemiskinan_2025'] < k['kemiskinan_2023'] else "meningkat"))
    delta_miskin = abs(k['kemiskinan_2023'] - k['kemiskinan_2025'])

    nib_html  = _build_nib_tren_html(k)
    emp_html  = _build_emp_tren_html(k)
    inv_html  = _build_inv_tren_html(k)
    pend_html = _build_pend_html(k)
    pend_suffix = (f"<br><br><strong>Kapasitas SDM:</strong> {pend_html}" if pend_html else "")

    if score >= 4:
        status = "Baik"; emoji = "✅"; cls = "good"
        alasan = (
            f"Kecamatan <strong>{k['kecamatan']}</strong> mencapai status <strong>BAIK</strong> "
            f"berdasarkan evaluasi multi-indikator ekonomi 2023–2025."
            f"<br><br>{nib_html}"
            f"<br><br>{emp_html}"
            f"<br><br><strong>Kemiskinan:</strong> tren {trend_miskin} — dari {fmt(k['kemiskinan_2023'])} KK (2023) "
            f"→ {fmt(k['kemiskinan_2024'])} KK (2024) → {fmt(k['kemiskinan_2025'])} KK (2025), "
            f"berkurang {fmt(delta_miskin)} keluarga dalam 2 tahun."
            f"<br><br>{inv_html}"
            f"{pend_suffix}"
        )
        kekuatan = [
            f"NIB UMKM tumbuh {'+' if g>=0 else ''}{g:.1f}% YoY — ekosistem usaha dinamis",
            f"Pasar kerja sehat — pengangguran terkendali",
            f"Kemiskinan {trend_miskin} — program pemberdayaan efektif",
            f"Investasi aktif — daya tarik ekonomi tinggi",
        ]
        if pend_html:
            kekuatan.append(f"Infrastruktur pendidikan memadai — SDM lokal terkelola")
        rekos = [
            f"Tingkatkan digitalisasi UMKM — targetkan {int(k['nib_total']*0.3):,} pelaku usaha ikuti pelatihan e-commerce",
            f"Kembangkan inkubasi startup lokal untuk memanfaatkan momentum investasi",
            f"Replikasi model pemberdayaan {k['kecamatan']} ke kecamatan Perlu Perhatian",
            f"Pertahankan program sosial untuk {fmt(k['kemiskinan_2025'])} KK miskin yang tersisa",
        ]

    elif score >= 1:
        status = "Sedang"; emoji = "⚠️"; cls = "medium"
        alasan = (
            f"Kecamatan <strong>{k['kecamatan']}</strong> berada pada status <strong>SEDANG</strong> "
            f"— perkembangan ekonomi belum merata, 2023–2025."
            f"<br><br>{nib_html}"
            f"<br><br>{emp_html}"
            f"<br><br><strong>Kemiskinan:</strong> {fmt(k['kemiskinan_2023'])} KK (2023) "
            f"→ {fmt(k['kemiskinan_2024'])} KK (2024) → {fmt(k['kemiskinan_2025'])} KK (2025) — "
            f"tren {trend_miskin}, penurunan {fmt(delta_miskin)} KK perlu diakselerasi."
            f"<br><br>{inv_html}"
            f"{pend_suffix}"
        )
        kekuatan = [
            f"{fmt(k['nib_total'])} unit UMKM terdaftar — basis usaha cukup kuat",
            f"Kemiskinan {trend_miskin} — ada progres pemberdayaan",
            f"Investasi masih berjalan — ada minat investor",
        ]
        kelemahan = [
            f"Pengangguran di atas target kota 4% — perlu program vokasi",
            f"Sektor informal ({fmt(k['sektor_informal'])} KK) mendominasi — rentan guncangan",
            f"{fmt(k['kemiskinan_2025'])} KK masih dalam kondisi miskin",
        ]
        rekos = [
            f"Buka program pelatihan vokasi intensif — targetkan pengangguran <4% dalam 18 bulan",
            f"Formalisasi {int(k['sektor_informal']*0.3):,} pekerja informal via pendampingan NIB dan BPJS",
            f"Akselerasi investasi padat karya — dorong industri yang serap >500 tenaga kerja lokal",
            f"Verifikasi ulang {fmt(k['kemiskinan_2025'])} KK miskin untuk optimasi bansos dan modal usaha",
        ]

    else:
        status = "Perlu Perhatian"; emoji = "🔴"; cls = "danger"
        alasan = (
            f"Kecamatan <strong>{k['kecamatan']}</strong> memerlukan <strong>PERHATIAN KHUSUS</strong> "
            f"berdasarkan konvergensi beberapa indikator kritis 2023–2025."
            f"<br><br><strong>Kemiskinan persisten:</strong> "
            f"{fmt(k['kemiskinan_2023'])} KK (2023) → {fmt(k['kemiskinan_2024'])} KK (2024) "
            f"→ {fmt(k['kemiskinan_2025'])} KK (2025) — "
            f"tren {trend_miskin}{'.' if trend_miskin=='menurun' else ', kondisi semakin memburuk.'}"
            f"<br><br>{emp_html}"
            f"Dominasi sektor informal ({fmt(k['sektor_informal'])} KK) membuat warga rentan guncangan ekonomi."
            f"<br><br>{nib_html}"
            f"<br><br>{inv_html}"
            f"{pend_suffix}"
        )
        kekuatan = [
            f"{fmt(k['nib_total'])} unit usaha terdaftar — ada basis ekonomi yang bisa dikembangkan",
            f"Investasi {fmtM(k['investasi_miliar'])} — ada potensi yang bisa dioptimalkan",
        ]
        kelemahan = [
            f"Pengangguran jauh di atas rata-rata kota",
            f"{fmt(k['kemiskinan_2025'])} KK miskin — konsentrasi kemiskinan tinggi",
            f"Sektor informal mendominasi ({fmt(k['sektor_informal'])} KK) — rentan guncangan",
            f"NIB growth {'+' if g>=0 else ''}{g:.1f}% — ekosistem usaha belum bergerak",
        ]
        rekos = [
            f"Jadikan {k['kecamatan']} prioritas pengentasan kemiskinan — modal usaha mikro + beasiswa vokasi 1.000 KK",
            f"Bentuk task force lintas OPD (Dinsos + Diskopindag + Disnaker) untuk program terpadu",
            f"Fasilitasi job fair lokal — targetkan serap {int(k['pct_tidak_bekerja']*k['tenaga_kerja_total']/100*0.5):,} pencari kerja",
            f"Dorong investasi padat karya — target {fmt(min(2000,int(k['kemiskinan_2025']*0.3)))} lapangan kerja baru dalam 2 tahun",
            f"Percepat verifikasi dan penyaluran bansos untuk {fmt(k['kemiskinan_2025'])} KK miskin terverifikasi",
        ]

    result = {
        "status": status, "emoji": emoji, "cls": cls, "score": score,
        "alasan": alasan, "kekuatan": kekuatan, "rekos": rekos,
        "komponen": komp,
    }
    if score >= 1 and score < 4:
        result["kelemahan"] = kelemahan if 'kelemahan' in locals() else []
    if score < 1:
        result["kelemahan"] = kelemahan
    return result
def get_justifikasi(k: dict) -> dict:
    """Ambil justifikasi — coba AI dulu, fallback ke lokal."""
    local = justifikasi_lokal(k)
    if AI_PROVIDER == "local":
        local["ai_error"] = "Tidak ada API key AI yang dikonfigurasi (GEMINI_API_KEY / OPENAI_API_KEY)"
        return local
    prompt = prompt_justifikasi_kecamatan(k, local["status"])
    ai_text, ai_error = call_ai(prompt, max_tokens=700)
    if ai_text:
        local["ai_text"] = ai_text
        local["ai_provider"] = AI_PROVIDER
    else:
        local["ai_error"] = ai_error or "AI mengembalikan teks kosong"
    return local


def get_analisis_berita(berita: list) -> str:
    if AI_PROVIDER != "local" and berita:
        result, _ = call_ai(prompt_analisis_sentimen_berita(berita), max_tokens=500)
        if result: return result
    # Fallback lokal
    pos = sum(1 for b in berita if b['sentimen']=='positif')
    neg = sum(1 for b in berita if b['sentimen']=='negatif')
    top_kat = max(set(b['kategori'] for b in berita), key=lambda k: sum(1 for b in berita if b['kategori']==k))
    return (
        f"Dari {len(berita)} berita ekonomi Surabaya yang dianalisis, sentimen "
        f"{'positif' if pos>neg else 'negatif'} mendominasi dengan {max(pos,neg)} dari {len(berita)} berita. "
        f"Sektor <strong>{top_kat.upper()}</strong> mendapatkan porsi pemberitaan terbesar. "
        f"Isu-isu kritis yang perlu mendapat respons kebijakan segera meliputi: "
        f"akses permodalan UMKM, ketidakcocokan keahlian tenaga kerja, dan konsentrasi kemiskinan di beberapa kecamatan padat. "
        f"Dinkominfo disarankan untuk merespons pemberitaan negatif ({neg} berita) secara proaktif "
        f"melalui program komunikasi publik yang terukur."
    )


def get_analisis_sosmed(sosmed: list) -> str:
    if AI_PROVIDER != "local" and sosmed:
        result, _ = call_ai(prompt_analisis_sentimen_sosmed(sosmed), max_tokens=450)
        if result: return result
    # Fallback lokal
    neg = sum(1 for s in sosmed if s['sentimen']=='negatif')
    top_kat = max(set(s['kategori'] for s in sosmed), key=lambda k: sum(1 for s in sosmed if s['kategori']==k)) if sosmed else "umkm"
    return (
        f"Analisis {len(sosmed)} post media sosial menunjukkan bahwa keluhan warga Surabaya didominasi "
        f"oleh isu <strong>{top_kat.upper()}</strong>. Sebanyak <strong>{neg} dari {len(sosmed)} post</strong> "
        f"mengandung sentimen negatif — mengindikasikan gap antara harapan warga dan kondisi aktual. "
        f"Keluhan terbanyak: PHK dan kesulitan mencari kerja, akses permodalan UMKM yang sulit, "
        f"harga sembako yang tinggi, dan akses bansos yang tidak merata. "
        f"Dinkominfo disarankan untuk membuka kanal pengaduan digital yang responsif dan memfasilitasi "
        f"dialog langsung antara warga dengan OPD terkait."
    )


# ── AI Insight untuk Chart Visualisasi ───────────────────────────────────

def prompt_chart_insight(chart_title: str, chart_type: str, data: dict, context: dict) -> str:
    """Bangun prompt kontekstual untuk insight chart dari halaman Analisis Data."""
    ringkasan  = data.get("ringkasan", "")
    statistik  = data.get("statistik", "")
    jml        = data.get("jumlah_data", 0)
    extra      = data.get("extra", {})

    kec_ctx = context.get("kecamatan", "Semua Kecamatan")
    thn_ctx = context.get("tahun", "Semua Tahun")
    ind_ctx = context.get("indikator", "Semua Indikator")

    extra_str = ""
    if extra:
        extra_str = "\nKonteks tambahan:\n" + "\n".join(f"  {k}: {v}" for k,v in extra.items() if v)

    return f"""Kamu adalah analis ekonomi senior Dinkominfo Kota Surabaya yang sedang membaca dashboard SIET (Sistem Informasi Ekonomi Terpadu).

Kamu melihat visualisasi: "{chart_title}"
Filter aktif: Kecamatan={kec_ctx} | Tahun={thn_ctx} | Indikator={ind_ctx}
Jumlah data: {jml} titik

DATA VISUALISASI:
{ringkasan}

STATISTIK RINGKAS:
{statistik}
{extra_str}

Tulis insight analitis dalam 3-4 kalimat yang:
1. Menyebut nama kecamatan/angka SPESIFIK dari data (bukan generik)
2. Menjelaskan APA ARTINYA angka tertinggi dan terendah dalam konteks ekonomi Surabaya
3. Menunjukkan POLA atau ANOMALI yang menarik dari data
4. Menutup dengan 1 rekomendasi kebijakan KONKRET untuk Pemkot Surabaya

Gunakan bahasa Indonesia formal yang mengalir seperti laporan analis — bukan poin-poin, bukan template.
WAJIB sebut nama kecamatan dan angka nyata dari data di atas. Jangan pakai kalimat pembuka seperti "Berdasarkan data..." atau "Visualisasi ini menunjukkan..."."""


def get_chart_insight(chart_title: str, chart_type: str, data: dict, context: dict) -> str:
    """
    Generate AI insight untuk satu chart visualisasi menggunakan Gemini.
    Fallback ke analisis statistik lokal jika API tidak tersedia.
    """
    if AI_PROVIDER != "local":
        prompt = prompt_chart_insight(chart_title, chart_type, data, context)
        result, _ = call_ai(prompt, max_tokens=350)
        if result:
            return result

    # Fallback lokal — parsing dari data ringkasan yang dikirim frontend
    ringkasan = data.get("ringkasan", "")
    statistik = data.get("statistik", "")
    extra     = data.get("extra", {})

    if statistik:
        return (
            f"Dari visualisasi <strong>{chart_title}</strong>: {statistik}. "
            f"Aktifkan Gemini API untuk insight analitis yang lebih mendalam dan kontekstual."
        )
    if extra:
        top1 = extra.get("top1",""); top1_val = extra.get("top1_val","")
        if top1 and top1_val:
            return (
                f"<strong>{top1}</strong> mencatat nilai tertinggi ({top1_val}) pada visualisasi {chart_title}. "
                f"Aktifkan Gemini API untuk analisis lebih lanjut."
            )
    return f"Data {chart_title} berhasil dimuat. Aktifkan Gemini API untuk mendapatkan insight otomatis."