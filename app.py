"""
SIET Surabaya v5 — Flask Application
Penyusun: Intan Ayu Lestari (23031554051) — Dinkominfo Surabaya 2026
"""
import json
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, jsonify, redirect, url_for, request, session, abort

app   = Flask(__name__)
app.secret_key = "siet_dinkominfo_surabaya_2026_v5"
BASE  = Path(__file__).parent
SIET  = BASE / "static" / "data" / "siet_data.json"
BERTA = BASE / "static" / "data" / "berita.json"
SOSMD = BASE / "static" / "data" / "sosmed.json"

USERS = {
    "admin":      {"password":"siet2026",  "nama":"Administrator",       "role":"Admin"},
    "dinkominfo": {"password":"surabaya",  "nama":"Operator Dinkominfo",  "role":"Operator"},
    "intan":      {"password":"unesa2026", "nama":"Intan Ayu Lestari",   "role":"Mahasiswa"},
}

def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*a, **kw)
    return dec

def load(path):
    p = Path(path)
    return json.load(open(p, encoding="utf-8")) if p.exists() else {}

# ── Auth ─────────────────────────────────────────────────────────────────
@app.route("/login", methods=["GET","POST"])
def login():
    if "user" in session: return redirect(url_for("dashboard"))
    error = None
    if request.method == "POST":
        u = request.form.get("username","").strip().lower()
        p = request.form.get("password","")
        if u in USERS and USERS[u]["password"] == p:
            session.update({"user":u, "nama":USERS[u]["nama"], "role":USERS[u]["role"]})
            return redirect(url_for("dashboard"))
        error = "Nama pengguna atau kata sandi salah."
    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

# ── Pages ────────────────────────────────────────────────────────────────
@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html", user=session.get("nama"), role=session.get("role"))

# ── API: Data Ekonomi ─────────────────────────────────────────────────────
@app.route("/api/siet")
@login_required
def api_siet():
    d = load(SIET)
    if not d: abort(500, "Jalankan python etl.py terlebih dahulu")
    return jsonify(d)

@app.route("/api/kecamatan")
@login_required
def api_kecamatan():
    d = load(SIET)
    kecs = d.get("kecamatan_summary", [])
    # Filter support
    nama = request.args.get("nama","")
    if nama: kecs = [k for k in kecs if k["kecamatan"] == nama.upper()]
    return jsonify(kecs)

@app.route("/api/tren")
@login_required
def api_tren():
    d = load(SIET)
    tahun = request.args.get("tahun","")
    def filt(lst):
        return [x for x in lst if str(x.get("tahun",""))==tahun] if tahun else lst
    return jsonify({
        "nib": filt(d.get("tren_nib",[])),
        "investasi": filt(d.get("tren_investasi",[])),
        "ketenagakerjaan": filt(d.get("tren_ketenagakerjaan",[])),
        "kemiskinan": filt(d.get("tren_kemiskinan",[])),
    })

# ── API: Aspirasi ────────────────────────────────────────────────────────
@app.route("/api/berita")
@login_required
def api_berita():
    d = load(BERTA)
    items = d.get("data", [])
    kat  = request.args.get("kategori","")
    sent = request.args.get("sentimen","")
    if kat:  items = [x for x in items if x.get("kategori")==kat]
    if sent: items = [x for x in items if x.get("sentimen")==sent]
    return jsonify({"data":items, "statistik":d.get("statistik",{}), "total":len(items), "meta":d.get("meta",{})})

@app.route("/api/sosmed")
@login_required
def api_sosmed():
    d = load(SOSMD)
    items = d.get("data", [])
    kat  = request.args.get("kategori","")
    sent = request.args.get("sentimen","")
    plat = request.args.get("platform","")
    if kat:  items = [x for x in items if x.get("kategori")==kat]
    if sent: items = [x for x in items if x.get("sentimen")==sent]
    if plat: items = [x for x in items if x.get("platform")==plat]
    return jsonify({"data":items, "statistik":d.get("statistik",{}), "total":len(items), "meta":d.get("meta",{})})

# ── API: AI Justifikasi ───────────────────────────────────────────────────
@app.route("/api/justifikasi/<nama_kec>")
@login_required
def api_justifikasi(nama_kec):
    from ai_analysis import get_justifikasi
    d = load(SIET)
    kecs = d.get("kecamatan_summary", [])
    k = next((x for x in kecs if x["kecamatan"].upper()==nama_kec.upper()), None)
    if not k: abort(404, f"Kecamatan {nama_kec} tidak ditemukan")

    # Sertakan data multi-tahun agar justifikasi menampilkan tren semua tahun
    nama_upper = nama_kec.upper()

    # NIB per tahun
    nib_per_tahun = {}
    for thn, rows in d.get("nib_per_tahun", {}).items():
        row = next((r for r in rows if r.get("kecamatan","").upper() == nama_upper), None)
        if row:
            nib_per_tahun[thn] = row

    # Ketenagakerjaan per tahun
    emp_per_tahun = {}
    for thn, rows in d.get("ketenagakerjaan_per_tahun", {}).items():
        row = next((r for r in rows if r.get("kecamatan","").upper() == nama_upper), None)
        if row:
            emp_per_tahun[thn] = row

    # Investasi per tahun
    inv_per_tahun = {}
    for thn, rows in d.get("investasi_per_tahun", {}).items():
        row = next((r for r in rows if r.get("kecamatan","").upper() == nama_upper), None)
        if row:
            inv_per_tahun[thn] = row

    # Pendidikan kecamatan
    pend_kec = [p for p in d.get("pendidikan_kecamatan", [])
                if str(p.get("kecamatan","")).upper() == nama_upper]

    k["_nib_per_tahun"]  = nib_per_tahun
    k["_emp_per_tahun"]  = emp_per_tahun
    k["_inv_per_tahun"]  = inv_per_tahun
    k["_pendidikan"]     = pend_kec

    result = get_justifikasi(k)
    return jsonify(result)

@app.route("/api/analisis-berita")
@login_required
def api_analisis_berita():
    from ai_analysis import get_analisis_berita
    d = load(BERTA)
    teks = get_analisis_berita(d.get("data",[]))
    return jsonify({"analisis": teks, "provider": "local"})

@app.route("/api/analisis-sosmed")
@login_required
def api_analisis_sosmed():
    from ai_analysis import get_analisis_sosmed
    d = load(SOSMD)
    teks = get_analisis_sosmed(d.get("data",[]))
    return jsonify({"analisis": teks, "provider": "local"})

# ── API: Scrape ───────────────────────────────────────────────────────────
@app.route("/api/scrape", methods=["POST"])
@login_required
def api_scrape():
    try:
        from scraper import run_scraper
        run_scraper()
        db = load(BERTA); ds = load(SOSMD)
        return jsonify({"status":"ok","berita":db.get("meta",{}).get("jumlah",0),"sosmed":ds.get("meta",{}).get("jumlah",0)})
    except Exception as e:
        return jsonify({"status":"error","message":str(e)}), 500

# ── API: AI Insight untuk Chart Analisis Data ────────────────────────────
@app.route("/api/ai-insight", methods=["POST"])
@login_required
def api_ai_insight():
    """
    Endpoint generik: terima payload data chart dari frontend,
    kirim ke Gemini (via ai_analysis.py), kembalikan insight sebagai teks.
    Body JSON: { chart_id, chart_title, chart_type, data, context }
    """
    from ai_analysis import get_chart_insight

    body        = request.get_json(force=True) or {}
    chart_id    = body.get("chart_id", "")
    chart_title = body.get("chart_title", chart_id)
    chart_type  = body.get("chart_type", "bar")
    data        = body.get("data", {})
    context     = body.get("context", {})

    try:
        insight = get_chart_insight(chart_title, chart_type, data, context)
        return jsonify({
            "insight":    insight,
            "provider":   "gemini",
            "chart_id":   chart_id,
        })
    except Exception as e:
        app.logger.warning(f"AI Insight error ({chart_id}): {e}")
        return jsonify({"insight": "", "provider": "error", "error": str(e)}), 500

# ── Backward compat ───────────────────────────────────────────────────────
@app.route("/api/data")
@login_required
def api_data(): return api_siet()

if __name__ == "__main__":
    print("="*50)
    print("  SIET v5 — http://localhost:5000")
    print("  Login : admin / siet2026")
    print("="*50)
    app.run(debug=True, port=5000)