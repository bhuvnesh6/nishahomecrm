# Nisha Homes - Backend + Database + Login pack (Flask)
# =====================================================
# Bhuvanesh bhaiya, app.py mein sirf 2 line jodni hain:
#     from nisha_backend import nisha_backend_bp
#     app.register_blueprint(nisha_backend_bp)
# Local test: default admin local_config.py se ban jayega (file .gitignore mein hai).
# local_config.py na ho to pehli baar /backend-setup kholo, apna admin banao.
# Database project folder / container ke BAHAR rahegi (Docker mein /data
# volume, bina Docker ke ~/nisha-homes-data), taaki git pull ya container
# dobara banne par data delete na ho. Purani DB safe rahegi.
# Password hash hokar save hota hai,
# plain password kahin nahi dikhta.

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import wraps

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

nisha_backend_bp = Blueprint("nisha_backend", __name__)


def _data_dir():
    # 1) NISHA_DATA_DIR diya ho to wahi (Docker compose /data deta hai).
    # 2) Docker volume /data maujood ho to wahi.
    # 3) Warna ghar ke folder mein ~/nisha-homes-data - project folder
    #    ke bahar, git pull se data kabhi delete nahi hoga.
    env_dir = os.environ.get("NISHA_DATA_DIR")
    if env_dir:
        return env_dir
    if os.path.isdir("/data"):
        return "/data"
    return os.path.join(os.path.expanduser("~"), "nisha-homes-data")


DATA_DIR = _data_dir()
DB_PATH = os.environ.get("NISHA_BACKEND_DB", os.path.join(DATA_DIR, "nisha_backend.db"))

BOTS = [
    ("gm", "Master GM Bot"), ("chief-repair", "Chief Repair Bot"),
    ("watchdog", "Watchdog Bot"), ("garbage-filter", "Garbage Filter Bot"),
    ("listing", "Listing Bot"), ("content-library", "Content Library Bot"),
    ("social", "Social Media Bot"), ("gmb-review", "Google Business + Review Bot"),
    ("rohan-audit", "Rohan Call Audit Bot"), ("trainer", "Trainer Bot"),
    ("meta", "Meta Campaign Bot"), ("followup", "Follow-up Bot"),
    ("portal", "Portal Posting Bot"), ("whatsapp", "WhatsApp Engagement Bot"),
    ("lead-analysis", "Lead Analysis Bot"), ("inventory-analysis", "Inventory Analysis Bot"),
    ("call-accountability", "Call Accountability Bot"), ("site-visit", "Site Visit Bot"),
    ("intelligence-hub", "Intelligence Hub Bot"), ("content", "Content Production Bot"),
    ("data", "Data Bot"),
]


def db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
      password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'admin');
    CREATE TABLE IF NOT EXISTS leads(
      id INTEGER PRIMARY KEY, name TEXT, phone_last4 TEXT, phone_hash TEXT UNIQUE,
      assigned_to TEXT, status TEXT DEFAULT 'Pending', source TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS inventory(
      id INTEGER PRIMARY KEY, title TEXT, location TEXT, price TEXT,
      dealer_last4 TEXT, status TEXT DEFAULT 'Price confirm karna hai',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS bots(
      id TEXT PRIMARY KEY, name TEXT, is_on INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS social_connections(
      platform TEXT PRIMARY KEY, connected INTEGER DEFAULT 0, handle TEXT);
    CREATE TABLE IF NOT EXISTS activity_log(
      id INTEGER PRIMARY KEY, action TEXT, detail TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS call_logs(
      id INTEGER PRIMARY KEY, lead_id INTEGER, call_status TEXT,
      customer_response TEXT, interest TEXT, objection TEXT, note TEXT,
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS site_visits(
      id INTEGER PRIMARY KEY, lead_id INTEGER, visit_date TEXT, note TEXT,
      status TEXT DEFAULT 'Scheduled',
      created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS settings(
      key TEXT PRIMARY KEY, value TEXT);
    """)
    # v4: purani DB par bhi naye column jod do (data delete nahi hoga)
    for table, col, ddl in [
        ("leads","phone","TEXT"),("leads","location","TEXT"),
        ("leads","budget","TEXT"),("leads","property_type","TEXT"),
        ("leads","note","TEXT"),("leads","ai_enabled","INTEGER DEFAULT 1"),
        ("leads","followup","TEXT"),("leads","lead_type","TEXT DEFAULT 'Buying'"),
        ("inventory","published","INTEGER DEFAULT 0"),
        ("inventory","bhk","TEXT"),("inventory","dealer_phone","TEXT"),
        # v5: social OAuth token/status (token API mein kabhi nahi jata)
        ("social_connections","account_id","TEXT"),
        ("social_connections","access_token","TEXT"),
        ("social_connections","refresh_token","TEXT"),
        ("social_connections","token_expires_at","INTEGER"),
        ("social_connections","scopes","TEXT"),
        ("social_connections","connected_at","TEXT"),
        ("social_connections","last_error","TEXT"),
    ]:
        cols=[r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
    for bot_id, name in BOTS:
        conn.execute("INSERT OR IGNORE INTO bots(id,name,is_on) VALUES(?,?,1)", (bot_id, name))
    for p in ("facebook", "instagram", "youtube", "google_business"):
        conn.execute("INSERT OR IGNORE INTO social_connections(platform) VALUES(?)", (p,))
    _seed_default_admin(conn)
    conn.commit(); conn.close()

def _seed_default_admin(conn):
    # Sirf pehli baar (koi user na ho) default admin banao.
    # Id/password alag local_config.py file se aata hai jo .gitignore
    # mein hai; env var se bhi de sakte ho. File na ho to kuch nahi hoga,
    # phir /backend-setup se admin banta hai.
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]:
        return
    user = os.environ.get("DEFAULT_ADMIN_USERNAME")
    password = os.environ.get("DEFAULT_ADMIN_PASSWORD")
    if not (user and password):
        try:
            import local_config
            user = getattr(local_config, "DEFAULT_ADMIN_USERNAME", None)
            password = getattr(local_config, "DEFAULT_ADMIN_PASSWORD", None)
        except ImportError:
            return
    if user and password and len(password) >= 8:
        conn.execute(
            "INSERT OR IGNORE INTO users(username,password_hash,role) VALUES(?,?, 'admin')",
            (user, generate_password_hash(password)))


def log(action, detail=""):
    conn = db()
    conn.execute("INSERT INTO activity_log(action,detail) VALUES(?,?)", (action, detail))
    conn.commit(); conn.close()


def login_required(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        init_db()
        if not session.get("backend_user"):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "login required"}), 401
            return redirect(url_for("nisha_backend.setup") if _no_users() else url_for("nisha_backend.login"))
        return fn(*a, **kw)
    return wrap


def _no_users():
    conn = db(); n = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]; conn.close()
    return n == 0


def _phone_parts(raw):
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) != 10:
        return None, None
    return digits[-4:], hashlib.sha256(digits.encode()).hexdigest()


@nisha_backend_bp.route("/backend-setup", methods=["GET", "POST"])
def setup():
    init_db()
    if not _no_users():
        return redirect(url_for("nisha_backend.login"))
    if request.method == "POST":
        u = (request.form.get("username") or "").strip()
        p = request.form.get("password") or ""
        if not u or len(p) < 8:
            return render_template("backend_login.html", setup=True,
                                   error="Naam likho aur password kam se kam 8 akshar ka rakho.")
        conn = db()
        conn.execute("INSERT INTO users(username,password_hash,role) VALUES(?,?, 'admin')",
                     (u, generate_password_hash(p)))
        conn.commit(); conn.close()
        session["backend_user"] = u
        log("setup", u)
        return redirect(url_for("nisha_backend.admin"))
    return render_template("backend_login.html", setup=True, error="")


@nisha_backend_bp.route("/backend-login", methods=["GET", "POST"])
def login():
    init_db()
    if _no_users():
        return redirect(url_for("nisha_backend.setup"))
    if request.method == "POST":
        u = (request.form.get("username") or "").strip()
        p = request.form.get("password") or ""
        conn = db(); row = conn.execute("SELECT * FROM users WHERE username=?", (u,)).fetchone(); conn.close()
        if row and check_password_hash(row["password_hash"], p):
            session["backend_user"] = u
            log("login", u)
            return redirect(url_for("nisha_backend.admin"))
        return render_template("backend_login.html", setup=False, error="Naam ya password galat hai.")
    return render_template("backend_login.html", setup=False, error="")


@nisha_backend_bp.route("/backend-logout")
def logout():
    session.pop("backend_user", None)
    return redirect(url_for("nisha_backend.login"))


@nisha_backend_bp.route("/backend-admin")
@login_required
def admin():
    conn = db()
    counts = {
        "leads": conn.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"],
        "unassigned": conn.execute("SELECT COUNT(*) c FROM leads WHERE assigned_to IS NULL OR assigned_to=''").fetchone()["c"],
        "inventory": conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"],
        "bots_on": conn.execute("SELECT COUNT(*) c FROM bots WHERE is_on=1").fetchone()["c"],
    }
    conn.close()
    return render_template("backend_admin.html", user=session.get("backend_user"), counts=counts)


@nisha_backend_bp.route("/control-panel")
@login_required
def control_panel():
    return render_template("control_panel.html")


@nisha_backend_bp.route("/dialer-test")
@login_required
def dialer_test():
    return render_template("dialer_test.html")


@nisha_backend_bp.route("/api/backend/health")
def health():
    init_db()
    cfg = _social_config()
    return jsonify({"ok": True, "pack": "nisha-homes-backend-pack", "version": 7,
                    "database": "ready", "database_outside_project": True,
                    "port": 7899, "setup_done": not _no_users(),
                    "social_config": {
                        "google_ready": bool(cfg["GOOGLE_CLIENT_ID"] and cfg["GOOGLE_CLIENT_SECRET"]),
                        "meta_ready": bool(cfg["META_APP_ID"] and cfg["META_APP_SECRET"])}})


@nisha_backend_bp.route("/api/backend/leads", methods=["GET", "POST"])
@login_required
def leads():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        last4, phash = _phone_parts(b.get("phone", ""))
        if not phash:
            conn.close(); return jsonify({"ok": False, "error": "10 digit number chahiye"}), 400
        digits = re.sub(r"\D", "", b.get("phone", ""))
        if digits.startswith("91") and len(digits) == 12: digits = digits[2:]
        if digits.startswith("0") and len(digits) == 11: digits = digits[1:]
        try:
            cur = conn.execute(
                "INSERT INTO leads(name,phone,phone_last4,phone_hash,assigned_to,status,source,location,budget,property_type,note,lead_type) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (b.get("name", ""), digits, last4, phash, b.get("assigned_to") or None,
                 b.get("status", "Pending"), b.get("source", ""), b.get("location", ""),
                 b.get("budget", ""), b.get("property_type", ""), b.get("note", ""),
                 b.get("lead_type", "Buying")))
            conn.commit(); lead_id = cur.lastrowid
        except sqlite3.IntegrityError:
            conn.close(); return jsonify({"ok": False, "error": "duplicate number, lead pehle se hai"}), 409
        conn.close(); log("lead_add", str(lead_id))
        return jsonify({"ok": True, "id": lead_id, "phone_last4": last4})
    rows = [dict(r) for r in conn.execute(
        "SELECT id,name,phone,phone_last4,assigned_to,status,source,location,budget,property_type,note,ai_enabled,followup,lead_type,created_at FROM leads ORDER BY id DESC")]
    conn.close()
    return jsonify({"ok": True, "leads": rows})


LEAD_FIELDS = ("name","assigned_to","status","source","location","budget",
               "property_type","note","followup","lead_type")

@nisha_backend_bp.route("/api/backend/leads/<int:lead_id>", methods=["PATCH", "DELETE"])
@login_required
def lead_update(lead_id):
    conn = db()
    if request.method == "DELETE":
        cur = conn.execute("DELETE FROM leads WHERE id=?", (lead_id,))
        conn.commit(); conn.close()
        if not cur.rowcount:
            return jsonify({"ok": False, "error": "lead not found"}), 404
        log("lead_delete", str(lead_id))
        return jsonify({"ok": True, "deleted": lead_id})
    b = request.get_json(silent=True) or {}
    for f in LEAD_FIELDS:
        if f in b:
            conn.execute(f"UPDATE leads SET {f}=? WHERE id=?", (b[f] or None, lead_id))
    if "ai_enabled" in b:
        conn.execute("UPDATE leads SET ai_enabled=? WHERE id=?",
                     (1 if b["ai_enabled"] else 0, lead_id))
    conn.commit()
    row = conn.execute("SELECT id,name,phone,phone_last4,assigned_to,status,location,budget,property_type,note,ai_enabled,followup,lead_type FROM leads WHERE id=?",
                       (lead_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"ok": False, "error": "lead not found"}), 404
    log("lead_update", str(lead_id))
    return jsonify({"ok": True, "lead": dict(row)})


@nisha_backend_bp.route("/api/backend/leads/<int:lead_id>/call-log", methods=["GET", "POST"])
@login_required
def call_log(lead_id):
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        cur = conn.execute(
            "INSERT INTO call_logs(lead_id,call_status,customer_response,interest,objection,note) VALUES(?,?,?,?,?,?)",
            (lead_id, b.get("call_status",""), b.get("customer_response",""),
             b.get("interest",""), b.get("objection",""), b.get("note","")))
        if b.get("call_status"):
            conn.execute("UPDATE leads SET status=? WHERE id=?", (b["call_status"], lead_id))
        if b.get("followup"):
            conn.execute("UPDATE leads SET followup=? WHERE id=?", (b["followup"], lead_id))
        conn.commit(); lid = cur.lastrowid; conn.close()
        log("call_log", str(lead_id))
        return jsonify({"ok": True, "id": lid})
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM call_logs WHERE lead_id=? ORDER BY id DESC", (lead_id,))]
    conn.close()
    return jsonify({"ok": True, "call_logs": rows})


@nisha_backend_bp.route("/api/backend/site-visits", methods=["GET", "POST"])
@login_required
def site_visits():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        cur = conn.execute(
            "INSERT INTO site_visits(lead_id,visit_date,note) VALUES(?,?,?)",
            (b.get("lead_id"), b.get("visit_date",""), b.get("note","")))
        conn.commit(); vid = cur.lastrowid; conn.close()
        log("site_visit", str(b.get("lead_id")))
        return jsonify({"ok": True, "id": vid})
    rows = [dict(r) for r in conn.execute(
        "SELECT sv.*, l.name AS lead_name, l.phone_last4 FROM site_visits sv "
        "LEFT JOIN leads l ON l.id=sv.lead_id ORDER BY sv.id DESC")]
    conn.close()
    return jsonify({"ok": True, "site_visits": rows})


@nisha_backend_bp.route("/api/backend/settings", methods=["GET", "POST"])
@login_required
def settings():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        for k, v in b.items():
            conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                         (k, str(v)))
        conn.commit()
    rows = {r["key"]: r["value"] for r in conn.execute("SELECT * FROM settings")}
    conn.close()
    return jsonify({"ok": True, "settings": rows})


@nisha_backend_bp.route("/api/backend/activity", methods=["GET"])
@login_required
def activity():
    conn = db()
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM activity_log ORDER BY id DESC LIMIT 100")]
    conn.close()
    return jsonify({"ok": True, "activity": rows})


@nisha_backend_bp.route("/api/backend/counts", methods=["GET"])
@login_required
def counts():
    conn = db()
    c = {
        "leads": conn.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"],
        "unassigned": conn.execute("SELECT COUNT(*) c FROM leads WHERE assigned_to IS NULL OR assigned_to=''").fetchone()["c"],
        "pooja": conn.execute("SELECT COUNT(*) c FROM leads WHERE assigned_to='Pooja'").fetchone()["c"],
        "meenu": conn.execute("SELECT COUNT(*) c FROM leads WHERE assigned_to='Meenu'").fetchone()["c"],
        "inventory": conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"],
        "bots_on": conn.execute("SELECT COUNT(*) c FROM bots WHERE is_on=1").fetchone()["c"],
        "site_visits": conn.execute("SELECT COUNT(*) c FROM site_visits").fetchone()["c"],
    }
    conn.close()
    return jsonify({"ok": True, "counts": c})


@nisha_backend_bp.route("/api/backend/inventory", methods=["GET", "POST"])
@login_required
def inventory():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        cur = conn.execute("INSERT INTO inventory(title,location,price,dealer_last4,bhk,dealer_phone) VALUES(?,?,?,?,?,?)",
                           (b.get("title", ""), b.get("location", ""),
                            b.get("price") or "Price confirm karna hai",
                            re.sub(r"\D", "", b.get("dealer_phone", ""))[-4:],
                            b.get("bhk", ""), re.sub(r"\D", "", b.get("dealer_phone", ""))[-10:]))
        conn.commit(); iid = cur.lastrowid; conn.close(); log("inventory_add", str(iid))
        return jsonify({"ok": True, "id": iid})
    rows = [dict(r) for r in conn.execute("SELECT * FROM inventory ORDER BY id DESC")]
    conn.close()
    return jsonify({"ok": True, "inventory": rows})


@nisha_backend_bp.route("/api/backend/bots", methods=["GET"])
@login_required
def bots():
    conn = db(); rows = [dict(r) for r in conn.execute("SELECT * FROM bots ORDER BY name")]; conn.close()
    return jsonify({"ok": True, "bots": rows})


@nisha_backend_bp.route("/api/backend/bots/<bot_id>/toggle", methods=["POST"])
@login_required
def bot_toggle(bot_id):
    b = request.get_json(silent=True) or {}
    conn = db(); row = conn.execute("SELECT * FROM bots WHERE id=?", (bot_id,)).fetchone()
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "bot not found"}), 404
    new = int(bool(b["on"])) if "on" in b else (0 if row["is_on"] else 1)
    conn.execute("UPDATE bots SET is_on=? WHERE id=?", (new, bot_id)); conn.commit(); conn.close()
    log("bot_toggle", f"{bot_id}={new}")
    return jsonify({"ok": True, "bot": {"id": bot_id, "is_on": new}})


# ============================================================
# v5: SOCIAL CONNECT - asal OAuth (Google + Meta Graph API)
# ------------------------------------------------------------
# YouTube + Google Business = Google OAuth (developer console)
# Facebook Page + Instagram = Meta Graph API OAuth
# Config server par Bhuvanesh khud bharega (.env / env var,
# ya local test mein social_config.py). Pack mein koi secret
# nahi hai. Token database (/data, project ke bahar) mein
# save hota hai, API/screen par kabhi nahi dikhta.
# Config na ho ya Meta app restricted ho to screen par saaf
# blocker aayega - jhootha Connected kabhi nahi dikhega.
# ============================================================

SOCIAL_PLATFORMS = ("facebook", "instagram", "youtube", "google_business")
SOCIAL_NAMES = {"facebook": "Facebook Page", "instagram": "Instagram",
                "youtube": "YouTube", "google_business": "Google Business"}
GOOGLE_SCOPES = {
    "youtube": ("openid email "
                "https://www.googleapis.com/auth/youtube.upload "
                "https://www.googleapis.com/auth/youtube.readonly"),
    "google_business": ("openid email "
                        "https://www.googleapis.com/auth/business.manage"),
}
META_SCOPES = {
    "facebook": "pages_show_list,pages_read_engagement,pages_manage_posts",
    "instagram": ("instagram_basic,instagram_content_publish,"
                  "pages_show_list,pages_read_engagement"),
}
META_GRAPH_VERSION = "v21.0"


def _read_dotenv():
    # .env file seedha code bhi padhega - SIRF tab jab .env
    # code ke saath wale folder mein ho (local run). Docker
    # image mein .env COPY nahi hoti (.dockerignore), wahan
    # config env_file/environment se hi aayegi. v6 README ka
    # 'Docker env na mile tab bhi' wala daawa galat tha - v7 fix.
    vals = {}
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, ".env"), os.path.join(os.getcwd(), ".env")):
        try:
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip().replace("export ", "")
                    v = v.strip().strip("\"'").strip()
                    if k and v:
                        vals.setdefault(k, v)
        except OSError:
            pass
    return vals


def _social_config():
    cfg = {}
    try:
        import social_config as _sc
    except ImportError:
        _sc = None
    dotenv = _read_dotenv()
    for key in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET",
                "META_APP_ID", "META_APP_SECRET", "PUBLIC_BASE_URL"):
        cfg[key] = (os.environ.get(key) or dotenv.get(key)
                    or (getattr(_sc, key, "") if _sc else "") or "").strip()
    return cfg


def _base_url(cfg=None):
    cfg = cfg or _social_config()
    if cfg["PUBLIC_BASE_URL"]:
        return cfg["PUBLIC_BASE_URL"].rstrip("/")
    proto = request.headers.get("X-Forwarded-Proto", request.scheme)
    return f"{proto}://{request.host}"


def _redirect_uri(provider, cfg=None):
    return f"{_base_url(cfg)}/social/callback/{provider}"


def _platform_provider(platform):
    return "google" if platform in GOOGLE_SCOPES else "meta"


def _missing_config(platform, cfg):
    if _platform_provider(platform) == "google":
        keys = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
    else:
        keys = ("META_APP_ID", "META_APP_SECRET")
    return [k for k in keys if not cfg[k]]


def _social_public_row(row, cfg):
    platform = row["platform"]
    return {
        "platform": platform,
        "name": SOCIAL_NAMES.get(platform, platform),
        "connected": bool(row["connected"]),
        "handle": row["handle"] or "",
        "account_id": row["account_id"] or "",
        "connected_at": row["connected_at"] or "",
        "last_error": row["last_error"] or "",
        "config_ready": not _missing_config(platform, cfg),
        "missing_config": _missing_config(platform, cfg),
        "redirect_uri": _redirect_uri(_platform_provider(platform), cfg),
        "connect_url": f"/social/connect/{platform}",
    }


def _http_json(url, data=None, headers=None):
    """POST (data dict) ya GET karke JSON lao. Error par saaf message."""
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            parsed = json.loads(raw)
            err = parsed.get("error") or {}
            if isinstance(err, dict):
                msg = err.get("message") or err.get("error_description") or raw[:300]
            else:
                msg = parsed.get("error_description") or str(err)
        except Exception:
            msg = raw[:300]
        raise RuntimeError(f"HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"network error: {e.reason}")


def _save_social(platform, connected, handle="", account_id="",
                 access_token=None, refresh_token=None, expires_in=None,
                 scopes="", error=""):
    conn = db()
    conn.execute(
        "UPDATE social_connections SET connected=?, handle=?, account_id=?, "
        "access_token=?, refresh_token=?, token_expires_at=?, scopes=?, "
        "connected_at=CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE connected_at END, "
        "last_error=? WHERE platform=?",
        (1 if connected else 0, handle, account_id, access_token,
         refresh_token,
         int(time.time()) + int(expires_in) if expires_in else None,
         scopes, 1 if connected else 0, error, platform))
    conn.commit(); conn.close()
    log("social_connect" if connected else "social_error",
        f"{platform} {handle or error}"[:200])


def _blocker_page(platform, cfg):
    missing = ", ".join(_missing_config(platform, cfg))
    provider = _platform_provider(platform)
    console = ("Google Cloud Console (APIs & Services > Credentials > "
               "OAuth client > Authorized redirect URIs)"
               if provider == "google" else
               "Meta App Dashboard (Facebook Login > Settings > "
               "Valid OAuth Redirect URIs)")
    return (
        "<!doctype html><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<body style='font-family:sans-serif;background:#FAF9F6;color:#2D3142;"
        "max-width:640px;margin:40px auto;padding:20px;line-height:1.7'>"
        f"<h2>{SOCIAL_NAMES[platform]} connect - ek step baaki hai</h2>"
        "<p>Connect wala code taiyaar hai. Server par ye config abhi "
        f"khali hai: <b>{missing}</b></p>"
        "<p>Server ki <b>.env</b> file mein ye bharo (README v6 mein "
        "step-by-step likha hai), phir container restart karo. "
        "Secret group/chat mein mat bhejo.</p>"
        f"<p>{console} mein ye redirect URL paste karo:</p>"
        f"<p><code style='background:#fff;padding:8px;display:block;"
        f"word-break:break-all'>{_redirect_uri(provider, cfg)}</code></p>"
        "<p><a href='/control-panel'>&larr; CRM par wapas</a></p></body>")


@nisha_backend_bp.route("/api/backend/social", methods=["GET"])
@login_required
def social():
    cfg = _social_config()
    conn = db()
    rows = [_social_public_row(r, cfg) for r in conn.execute(
        "SELECT * FROM social_connections ORDER BY platform")]
    conn.close()
    order = {p: i for i, p in enumerate(SOCIAL_PLATFORMS)}
    rows.sort(key=lambda r: order.get(r["platform"], 9))
    return jsonify({"ok": True, "social": rows})


@nisha_backend_bp.route("/social/connect/<platform>")
@login_required
def social_connect(platform):
    if platform not in SOCIAL_PLATFORMS:
        return jsonify({"ok": False, "error": "unknown platform"}), 404
    cfg = _social_config()
    if _missing_config(platform, cfg):
        return _blocker_page(platform, cfg), 200
    state = secrets.token_urlsafe(24)
    session["social_oauth_state"] = state
    session["social_oauth_platform"] = platform
    if _platform_provider(platform) == "google":
        params = {
            "client_id": cfg["GOOGLE_CLIENT_ID"],
            "redirect_uri": _redirect_uri("google", cfg),
            "response_type": "code",
            "scope": GOOGLE_SCOPES[platform],
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + \
            urllib.parse.urlencode(params)
    else:
        params = {
            "client_id": cfg["META_APP_ID"],
            "redirect_uri": _redirect_uri("meta", cfg),
            "response_type": "code",
            "scope": META_SCOPES[platform],
            "state": state,
        }
        url = (f"https://www.facebook.com/{META_GRAPH_VERSION}/dialog/oauth?"
               + urllib.parse.urlencode(params))
    return redirect(url)


def _finish_redirect(platform, ok, message):
    key = "social_msg" if ok else "social_error"
    return redirect("/control-panel?" + urllib.parse.urlencode(
        {key: f"{SOCIAL_NAMES[platform]}: {message}"}))


@nisha_backend_bp.route("/social/callback/google")
@login_required
def social_callback_google():
    platform = session.pop("social_oauth_platform", "")
    expected_state = session.pop("social_oauth_state", "")
    if platform not in GOOGLE_SCOPES:
        return redirect("/control-panel")
    if request.args.get("error"):
        msg = request.args.get("error_description") or request.args["error"]
        _save_social(platform, False, error=f"Google ne mana kiya: {msg}")
        return _finish_redirect(platform, False, f"connect nahi hua - {msg}")
    if not expected_state or request.args.get("state") != expected_state:
        _save_social(platform, False, error="state mismatch, dobara try karo")
        return _finish_redirect(platform, False, "dobara Connect dabao")
    cfg = _social_config()
    try:
        token = _http_json("https://oauth2.googleapis.com/token", data={
            "code": request.args.get("code", ""),
            "client_id": cfg["GOOGLE_CLIENT_ID"],
            "client_secret": cfg["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": _redirect_uri("google", cfg),
            "grant_type": "authorization_code",
        })
        access = token["access_token"]
        auth = {"Authorization": f"Bearer {access}"}
        handle, account_id = "", ""
        if platform == "youtube":
            info = _http_json(
                "https://www.googleapis.com/youtube/v3/channels"
                "?part=snippet&mine=true", headers=auth)
            items = info.get("items") or []
            if items:
                account_id = items[0].get("id", "")
                handle = (items[0].get("snippet") or {}).get("title", "")
        else:
            info = _http_json(
                "https://mybusinessaccountmanagement.googleapis.com"
                "/v1/accounts", headers=auth)
            accounts = info.get("accounts") or []
            if accounts:
                account_id = accounts[0].get("name", "")
                handle = accounts[0].get("accountName", "")
        if not handle:
            me = _http_json("https://openidconnect.googleapis.com"
                            "/v1/userinfo", headers=auth)
            handle = me.get("email", "")
            account_id = account_id or me.get("sub", "")
    except Exception as e:
        _save_social(platform, False, error=str(e)[:300])
        return _finish_redirect(platform, False, f"connect nahi hua - {e}")
    _save_social(platform, True, handle=handle, account_id=account_id,
                 access_token=access,
                 refresh_token=token.get("refresh_token"),
                 expires_in=token.get("expires_in"),
                 scopes=GOOGLE_SCOPES[platform])
    return _finish_redirect(platform, True, f"Connected - {handle}")


@nisha_backend_bp.route("/social/callback/meta")
@login_required
def social_callback_meta():
    platform = session.pop("social_oauth_platform", "")
    expected_state = session.pop("social_oauth_state", "")
    if platform not in META_SCOPES:
        return redirect("/control-panel")
    if request.args.get("error"):
        msg = (request.args.get("error_description")
               or request.args.get("error_message")
               or request.args["error"])
        _save_social(platform, False,
                     error=f"Meta ne mana kiya: {msg} "
                           "(app restricted ho to yahi aayega)")
        return _finish_redirect(platform, False, f"connect nahi hua - {msg}")
    if not expected_state or request.args.get("state") != expected_state:
        _save_social(platform, False, error="state mismatch, dobara try karo")
        return _finish_redirect(platform, False, "dobara Connect dabao")
    cfg = _social_config()
    graph = f"https://graph.facebook.com/{META_GRAPH_VERSION}"
    try:
        token = _http_json(graph + "/oauth/access_token?" + urllib.parse.urlencode({
            "client_id": cfg["META_APP_ID"],
            "client_secret": cfg["META_APP_SECRET"],
            "redirect_uri": _redirect_uri("meta", cfg),
            "code": request.args.get("code", ""),
        }))
        # Long-lived token (lagbhag 60 din) lene ki koshish
        try:
            long_token = _http_json(graph + "/oauth/access_token?" +
                                    urllib.parse.urlencode({
                "grant_type": "fb_exchange_token",
                "client_id": cfg["META_APP_ID"],
                "client_secret": cfg["META_APP_SECRET"],
                "fb_exchange_token": token["access_token"],
            }))
            if long_token.get("access_token"):
                token = long_token
        except Exception:
            pass
        user_token = token["access_token"]
        pages = _http_json(graph + "/me/accounts?" + urllib.parse.urlencode({
            "fields": "id,name,access_token,instagram_business_account{id,username}",
            "access_token": user_token,
        })).get("data") or []
        if not pages:
            raise RuntimeError("is login se koi Facebook Page nahi mila - "
                               "Page admin wale account se connect karo")
        if platform == "facebook":
            page = pages[0]
            _save_social(platform, True, handle=page.get("name", ""),
                         account_id=page.get("id", ""),
                         access_token=page.get("access_token") or user_token,
                         expires_in=token.get("expires_in"),
                         scopes=META_SCOPES[platform])
            return _finish_redirect(platform, True,
                                    f"Connected - {page.get('name', '')}")
        ig_page = next((p for p in pages
                        if p.get("instagram_business_account")), None)
        if not ig_page:
            raise RuntimeError("Page se Instagram Business account linked "
                               "nahi mila - pehle Instagram app/Page "
                               "settings mein link karo")
        ig = ig_page["instagram_business_account"]
        _save_social(platform, True, handle=ig.get("username", ""),
                     account_id=ig.get("id", ""),
                     access_token=ig_page.get("access_token") or user_token,
                     expires_in=token.get("expires_in"),
                     scopes=META_SCOPES[platform])
        return _finish_redirect(platform, True,
                                f"Connected - @{ig.get('username', '')}")
    except Exception as e:
        _save_social(platform, False, error=str(e)[:300])
        return _finish_redirect(platform, False, f"connect nahi hua - {e}")


@nisha_backend_bp.route("/api/backend/social/<platform>/disconnect",
                        methods=["POST"])
@login_required
def social_disconnect(platform):
    if platform not in SOCIAL_PLATFORMS:
        return jsonify({"ok": False, "error": "unknown platform"}), 404
    _save_social(platform, False)
    log("social_disconnect", platform)
    return jsonify({"ok": True, "platform": platform, "connected": False})


@nisha_backend_bp.route("/api/backend/inventory/<int:inv_id>", methods=["PATCH", "DELETE"])
@login_required
def inventory_update(inv_id):
    conn = db()
    if request.method == "DELETE":
        cur = conn.execute("DELETE FROM inventory WHERE id=?", (inv_id,))
        conn.commit(); conn.close()
        if not cur.rowcount:
            return jsonify({"ok": False, "error": "inventory not found"}), 404
        log("inventory_delete", str(inv_id))
        return jsonify({"ok": True, "deleted": inv_id})
    b = request.get_json(silent=True) or {}
    if "published" in b:
        conn.execute("UPDATE inventory SET published=?, status=? WHERE id=?",
                     (1 if b["published"] else 0,
                      "Published" if b["published"] else "Price confirm karna hai", inv_id))
    conn.commit()
    row = conn.execute("SELECT * FROM inventory WHERE id=?", (inv_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"ok": False, "error": "inventory not found"}), 404
    log("inventory_publish", str(inv_id))
    return jsonify({"ok": True, "inventory": dict(row)})
