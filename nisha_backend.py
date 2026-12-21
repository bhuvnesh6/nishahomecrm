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
    CREATE TABLE IF NOT EXISTS employee_actions(
      id INTEGER PRIMARY KEY, employee_id INTEGER, lead_id INTEGER,
      action TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    # v4: purani DB par bhi naye column jod do (data delete nahi hoga)
    for table, col, ddl in [
        ("leads","phone","TEXT"),("leads","location","TEXT"),
        ("leads","budget","TEXT"),("leads","property_type","TEXT"),
        ("leads","note","TEXT"),("leads","ai_enabled","INTEGER DEFAULT 1"),
        ("leads","followup","TEXT"),("leads","lead_type","TEXT DEFAULT 'Buying'"),
        # v8: employee permissions / round-robin / duplicate-exclude
        ("users","display_name","TEXT"),("users","permissions","TEXT"),
        ("users","in_round_robin","INTEGER DEFAULT 0"),
        ("users","can_see_all_leads","INTEGER DEFAULT 0"),
        ("users","duplicate_excluded","INTEGER DEFAULT 0"),
        ("users","active","INTEGER DEFAULT 1"),
        ("leads","email","TEXT"),("leads","interest","TEXT"),
        ("leads","assigned_to_id","INTEGER"),("leads","updated_at","TEXT"),
        ("call_logs","employee_id","INTEGER"),("call_logs","type","TEXT DEFAULT 'call'"),
        ("call_logs","next_follow_up","TEXT"),
        ("site_visits","employee_id","INTEGER"),("site_visits","property","TEXT"),
        ("inventory","published","INTEGER DEFAULT 0"),
        ("leads","external_id","TEXT"),("leads","phone_masked","TEXT"),
        ("leads","source_system","TEXT"),("leads","data_as_of","TEXT"),
        ("inventory","external_id","TEXT"),("inventory","source_system","TEXT"),
        ("inventory","data_as_of","TEXT"),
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
            if "active" in row.keys() and row["active"] == 0:
                return render_template("backend_login.html", setup=False, error="Ye account band hai. Admin se baat karo.")
            session["backend_user"] = u
            session["backend_user_id"] = row["id"]
            session["backend_role"] = row["role"]
            log("login", u)
            return redirect(url_for("nisha_backend.admin"))
        return render_template("backend_login.html", setup=False, error="Naam ya password galat hai.")
    return render_template("backend_login.html", setup=False, error="")


@nisha_backend_bp.route("/backend-logout")
def logout():
    session.pop("backend_user", None); session.pop("backend_user_id", None); session.pop("backend_role", None)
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
    return jsonify({"ok": True, "pack": "nisha-homes-backend-pack", "version": 9,
                    "database": "ready", "database_outside_project": True,
                    "port": 7899, "setup_done": not _no_users(), "watchdog_configured": bool(os.environ.get("NISHA_WATCHDOG_KEY")), "data_label": _setting("data_label",""),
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
        me = _current_user(conn)
        existing = conn.execute("SELECT id,assigned_to FROM leads WHERE phone=? ORDER BY id LIMIT 1", (digits,)).fetchone()
        if existing and not (me and me.get("duplicate_excluded")):
            conn.close(); return jsonify({"ok": False, "error": "duplicate",
                "existing_lead_id": existing["id"],
                "message": "duplicate number, lead pehle se hai"}), 409
        if existing:  # duplicate rule exclude: alag hash taaki unique lock na roke
            phash = phash + ":" + secrets.token_hex(4)
        assigned_to = b.get("assigned_to") or None
        assigned_id = b.get("assigned_to_id")
        if not assigned_to and not assigned_id:
            rr = _next_round_robin(conn)
            if rr:
                assigned_to, assigned_id = rr["name"], rr["id"]
        try:
            cur = conn.execute(
                "INSERT INTO leads(name,phone,phone_last4,phone_hash,assigned_to,assigned_to_id,status,source,location,budget,property_type,note,lead_type,email,interest,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                (b.get("name", ""), digits, last4, phash, assigned_to, assigned_id,
                 b.get("status", "Pending"), b.get("source", ""), b.get("location", ""),
                 b.get("budget", ""), b.get("property_type", ""), b.get("note", ""),
                 b.get("lead_type", "Buying"), b.get("email", ""), b.get("interest", "")))
            conn.commit(); lead_id = cur.lastrowid
        except sqlite3.IntegrityError:
            conn.close(); return jsonify({"ok": False, "error": "duplicate number, lead pehle se hai"}), 409
        _fire_webhook("new_lead", lead_id, digits, b.get("source", ""))
        conn.close(); log("lead_add", str(lead_id))
        return jsonify({"ok": True, "id": lead_id, "phone_last4": last4})
    me = _current_user(conn)
    q = ("SELECT id,name,phone,phone_last4,assigned_to,assigned_to_id,status,source,location,budget,"
         "property_type,note,ai_enabled,followup,lead_type,email,interest,created_at,updated_at,phone_masked,external_id,source_system,data_as_of FROM leads")
    if me and me["role"] != "admin" and not me.get("can_see_all_leads"):
        rows = [dict(r) for r in conn.execute(q + " WHERE assigned_to_id=? OR assigned_to=? ORDER BY id DESC",
                                              (me["id"], me["name"]))]
    else:
        rows = [dict(r) for r in conn.execute(q + " ORDER BY id DESC")]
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
    me = _current_user(conn)
    if "status" in b and me and me["role"] != "admin" and "status_update" not in me["permissions"]:
        conn.close(); return jsonify({"ok": False, "error": "status update permission nahi hai"}), 403
    for f in LEAD_FIELDS:
        if f in b:
            conn.execute(f"UPDATE leads SET {f}=? WHERE id=?", (b[f] or None, lead_id))
    if "ai_enabled" in b:
        conn.execute("UPDATE leads SET ai_enabled=? WHERE id=?",
                     (1 if b["ai_enabled"] else 0, lead_id))
    conn.execute("UPDATE leads SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (lead_id,))
    conn.commit()
    if "status" in b and me:
        _track_action(me["id"], lead_id, "status_change")
    row = conn.execute("SELECT id,name,phone,phone_last4,assigned_to,assigned_to_id,status,location,budget,property_type,note,ai_enabled,followup,lead_type,email,interest FROM leads WHERE id=?",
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
        me = _current_user(conn)
        if me and me["role"] != "admin" and "add_log" not in me["permissions"]:
            conn.close(); return jsonify({"ok": False, "error": "log add permission nahi hai"}), 403
        cur = conn.execute(
            "INSERT INTO call_logs(lead_id,call_status,customer_response,interest,objection,note,employee_id,type,next_follow_up) VALUES(?,?,?,?,?,?,?,?,?)",
            (lead_id, b.get("call_status",""), b.get("customer_response",""),
             b.get("interest",""), b.get("objection",""), b.get("note",""),
             (me or {}).get("id"), b.get("type","call"), b.get("next_follow_up","")))
        if me:
            _track_action(me["id"], lead_id, b.get("type","call"), conn=conn)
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
        me = _current_user(conn)
        if me and me["role"] != "admin" and "site_visit" not in me["permissions"]:
            conn.close(); return jsonify({"ok": False, "error": "site visit permission nahi hai"}), 403
        cur = conn.execute(
            "INSERT INTO site_visits(lead_id,visit_date,note,employee_id,property,status) VALUES(?,?,?,?,?,?)",
            (b.get("lead_id"), b.get("visit_date") or b.get("visit_at",""), b.get("note",""),
             b.get("employee_id") or (me or {}).get("id"), b.get("property",""),
             b.get("status","Scheduled")))
        if me:
            _track_action(me["id"], b.get("lead_id"), "site_visit", conn=conn)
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


# ============================================================
# v8 (21 Dec 2026): Bhuvanesh ke bataye naye features
# - Employee Call/WhatsApp kare, action track ho
# - Employee log add, site visit schedule, status update
# - Admin employee add kare (ID/password generate), permission set
# - Admin round-robin me employee add/remove kare
# - Admin set kare: employee saari leads dekhe ya sirf assigned
# - Duplicate rule kisi employee ke liye exclude ho sakta hai
# Saath me API spec wale /api/v1 endpoints (API key se).
# ============================================================

ALL_PERMISSIONS = ["call", "whatsapp", "add_log", "site_visit", "status_update"]
LEAD_STATUSES = ["new", "Pending", "called", "interested", "site_visit", "closed", "dead"]


def _user_dict(row):
    if not row:
        return None
    d = dict(row)
    try:
        perms = json.loads(d.get("permissions") or "[]")
    except Exception:
        perms = []
    return {"id": d["id"], "username": d["username"],
            "name": d.get("display_name") or d["username"],
            "role": d["role"], "active": bool(d.get("active", 1)),
            "permissions": perms,
            "in_round_robin": bool(d.get("in_round_robin")),
            "can_see_all_leads": bool(d.get("can_see_all_leads")),
            "duplicate_excluded": bool(d.get("duplicate_excluded"))}


def _current_user(conn=None):
    uid = session.get("backend_user_id")
    uname = session.get("backend_user")
    if not uid and not uname:
        return None
    own = conn is None
    conn = conn or db()
    row = None
    if uid:
        row = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not row and uname:
        row = conn.execute("SELECT * FROM users WHERE username=?", (uname,)).fetchone()
    if own:
        conn.close()
    return _user_dict(row)


def _track_action(employee_id, lead_id, action, conn=None):
    own = conn is None
    conn = conn or db()
    conn.execute("INSERT INTO employee_actions(employee_id,lead_id,action) VALUES(?,?,?)",
                 (employee_id, lead_id, action))
    if own:
        conn.commit(); conn.close()


def _next_round_robin(conn):
    rows = conn.execute(
        "SELECT * FROM users WHERE in_round_robin=1 AND active=1 ORDER BY id").fetchall()
    if not rows:
        return None
    ptr_row = conn.execute("SELECT value FROM settings WHERE key='rr_pointer'").fetchone()
    ptr = int(ptr_row["value"]) if ptr_row else 0
    chosen = rows[ptr % len(rows)]
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('rr_pointer',?)",
                 (str(ptr + 1),))
    conn.commit()
    return _user_dict(chosen)


def _fire_webhook(event, lead_id, phone, source):
    # Settings mein webhook_url ho to best-effort bhej do; fail ho to lead nahi rukegi.
    try:
        conn = db()
        row = conn.execute("SELECT value FROM settings WHERE key='webhook_url'").fetchone()
        conn.close()
        if not row or not row["value"]:
            return
        payload = json.dumps({"event": event, "lead_id": lead_id, "phone": phone,
                              "source": source}).encode()
        req = urllib.request.Request(row["value"], data=payload,
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3)
    except Exception:
        pass


def admin_required(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        init_db()
        me = _current_user()
        if not me:
            return jsonify({"ok": False, "error": "login required"}), 401
        if me["role"] != "admin":
            return jsonify({"ok": False, "error": "sirf admin kar sakta hai"}), 403
        return fn(*a, **kw)
    return wrap


# --- Employee Call / WhatsApp action track ---
@nisha_backend_bp.route("/api/backend/leads/<int:lead_id>/action", methods=["POST"])
@login_required
def lead_action(lead_id):
    b = request.get_json(silent=True) or {}
    action = b.get("action")
    if action not in ("call", "whatsapp"):
        return jsonify({"ok": False, "error": "action call ya whatsapp ho"}), 400
    conn = db(); me = _current_user(conn)
    lead = conn.execute("SELECT phone FROM leads WHERE id=?", (lead_id,)).fetchone()
    if not lead:
        conn.close(); return jsonify({"ok": False, "error": "lead not found"}), 404
    if me and me["role"] != "admin" and action not in me["permissions"]:
        conn.close(); return jsonify({"ok": False, "error": action + " permission nahi hai"}), 403
    if me:
        _track_action(me["id"], lead_id, action, conn=conn)
    conn.commit(); conn.close()
    phone = lead["phone"] or ""
    if len(re.sub(r"\D","",phone)) != 10:
        conn.close(); return jsonify({"ok": False, "error": "number masked hai, Call/WhatsApp nahi khulega", "masked": True}), 400
    link = "tel:+91" + phone if action == "call" else "https://wa.me/91" + phone
    return jsonify({"ok": True, "action": action, "link": link, "tracked": True})


# --- Admin: employee management ---
@nisha_backend_bp.route("/api/backend/employees", methods=["GET", "POST"])
@admin_required
def employees():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        name = (b.get("name") or "").strip()
        if not name:
            conn.close(); return jsonify({"ok": False, "error": "employee ka naam chahiye"}), 400
        base = re.sub(r"[^a-z0-9]", "", name.lower()) or "employee"
        username = base
        n = 1
        while conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            n += 1; username = base + str(n)
        password = b.get("password") or secrets.token_urlsafe(9)
        perms = [p for p in (b.get("permissions") or ALL_PERMISSIONS) if p in ALL_PERMISSIONS]
        cur = conn.execute(
            "INSERT INTO users(username,password_hash,role,display_name,permissions,"
            "in_round_robin,can_see_all_leads,duplicate_excluded,active) VALUES(?,?,?,?,?,?,?,?,1)",
            (username, generate_password_hash(password), b.get("role", "caller"), name,
             json.dumps(perms), 1 if b.get("in_round_robin") else 0,
             1 if b.get("can_see_all_leads") else 0,
             1 if b.get("duplicate_excluded") else 0))
        conn.commit(); uid = cur.lastrowid; conn.close()
        log("employee_add", username)
        # Password sirf is ek jawab mein dikhta hai, DB mein hash hai.
        return jsonify({"ok": True, "employee": {"id": uid, "name": name,
                        "username": username, "password": password,
                        "permissions": perms,
                        "in_round_robin": bool(b.get("in_round_robin")),
                        "can_see_all_leads": bool(b.get("can_see_all_leads")),
                        "duplicate_excluded": bool(b.get("duplicate_excluded"))}})
    rows = [_user_dict(r) for r in conn.execute("SELECT * FROM users ORDER BY id")]
    conn.close()
    return jsonify({"ok": True, "employees": rows})


@nisha_backend_bp.route("/api/backend/employees/<int:emp_id>", methods=["PATCH"])
@admin_required
def employee_update(emp_id):
    b = request.get_json(silent=True) or {}
    conn = db()
    row = conn.execute("SELECT * FROM users WHERE id=?", (emp_id,)).fetchone()
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "employee not found"}), 404
    if "permissions" in b:
        perms = [p for p in b["permissions"] if p in ALL_PERMISSIONS]
        conn.execute("UPDATE users SET permissions=? WHERE id=?", (json.dumps(perms), emp_id))
    for field in ("in_round_robin", "can_see_all_leads", "duplicate_excluded", "active"):
        if field in b:
            conn.execute(f"UPDATE users SET {field}=? WHERE id=?",
                         (1 if b[field] else 0, emp_id))
    if b.get("reset_password"):
        new_pw = secrets.token_urlsafe(9)
        conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                     (generate_password_hash(new_pw), emp_id))
        conn.commit()
        emp = _user_dict(conn.execute("SELECT * FROM users WHERE id=?", (emp_id,)).fetchone())
        conn.close(); log("employee_password_reset", str(emp_id))
        return jsonify({"ok": True, "employee": emp, "password": new_pw})
    conn.commit()
    emp = _user_dict(conn.execute("SELECT * FROM users WHERE id=?", (emp_id,)).fetchone())
    conn.close(); log("employee_update", str(emp_id))
    return jsonify({"ok": True, "employee": emp})


# --- Round-robin / assignment rules ---
def _assignment_rules(conn):
    rr = [r["id"] for r in conn.execute(
        "SELECT id FROM users WHERE in_round_robin=1 AND active=1 ORDER BY id")]
    dup = [r["id"] for r in conn.execute(
        "SELECT id FROM users WHERE duplicate_excluded=1 ORDER BY id")]
    return {"round_robin_employee_ids": rr, "duplicate_excluded_employee_ids": dup}


@nisha_backend_bp.route("/api/backend/assignment-rules", methods=["GET", "PATCH"])
@login_required
def assignment_rules():
    conn = db()
    if request.method == "PATCH":
        me = _current_user(conn)
        if not me or me["role"] != "admin":
            conn.close(); return jsonify({"ok": False, "error": "sirf admin kar sakta hai"}), 403
        b = request.get_json(silent=True) or {}
        if "round_robin_employee_ids" in b:
            conn.execute("UPDATE users SET in_round_robin=0")
            for uid in b["round_robin_employee_ids"]:
                conn.execute("UPDATE users SET in_round_robin=1 WHERE id=?", (uid,))
        if "duplicate_excluded_employee_ids" in b:
            conn.execute("UPDATE users SET duplicate_excluded=0")
            for uid in b["duplicate_excluded_employee_ids"]:
                conn.execute("UPDATE users SET duplicate_excluded=1 WHERE id=?", (uid,))
        conn.commit()
    rules = _assignment_rules(conn); conn.close()
    return jsonify({"ok": True, "data": rules})


# ============================================================
# API spec v1 (21 Dec) — X-API-Key header (env NISHA_API_KEY)
# ya login session. Key pack mein nahi hai, server par set karo.
# ============================================================

def api_key_or_login(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        init_db()
        key = os.environ.get("NISHA_API_KEY", "")
        given = request.headers.get("X-API-Key", "")
        if key and given and secrets.compare_digest(key, given):
            return fn(*a, **kw)
        if session.get("backend_user"):
            return fn(*a, **kw)
        return jsonify({"ok": False, "error": "API key ya login chahiye"}), 401
    return wrap


def _lead_public(r):
    d = dict(r)
    return {"id": d["id"], "name": d.get("name") or "", "phone": d.get("phone") or "",
            "email": d.get("email") or "", "source": d.get("source") or "",
            "status": d.get("status") or "", "assigned_to": d.get("assigned_to_id"),
            "assigned_to_name": d.get("assigned_to") or "",
            "interest": d.get("interest") or "", "budget": d.get("budget") or "",
            "created_at": d.get("created_at") or "", "updated_at": d.get("updated_at") or ""}


@nisha_backend_bp.route("/api/v1/leads", methods=["GET", "POST"])
@api_key_or_login
def v1_leads():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        last4, phash = _phone_parts(b.get("phone", ""))
        if not phash:
            conn.close(); return jsonify({"ok": False, "error": "10 digit phone chahiye"}), 400
        digits = re.sub(r"\D", "", b.get("phone", ""))
        if digits.startswith("91") and len(digits) == 12: digits = digits[2:]
        if digits.startswith("0") and len(digits) == 11: digits = digits[1:]
        existing = conn.execute("SELECT id FROM leads WHERE phone=? ORDER BY id LIMIT 1",
                                (digits,)).fetchone()
        if existing:
            conn.close()
            return jsonify({"ok": False, "error": "duplicate",
                            "existing_lead_id": existing["id"]}), 409
        assigned_to, assigned_id = b.get("assigned_to_name"), b.get("assigned_to")
        if not assigned_to and not assigned_id:
            rr = _next_round_robin(conn)
            if rr:
                assigned_to, assigned_id = rr["name"], rr["id"]
        cur = conn.execute(
            "INSERT INTO leads(name,phone,phone_last4,phone_hash,assigned_to,assigned_to_id,"
            "status,source,note,email,interest,budget,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)",
            (b.get("name", ""), digits, last4, phash, assigned_to, assigned_id,
             b.get("status", "new"), b.get("source", ""), b.get("note", ""),
             b.get("email", ""), b.get("interest", ""), b.get("budget", "")))
        conn.commit(); lead_id = cur.lastrowid
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        conn.close(); _fire_webhook("new_lead", lead_id, digits, b.get("source", ""))
        return jsonify({"ok": True, "data": _lead_public(row)})
    page = max(1, int(request.args.get("page", 1)))
    limit = min(500, max(1, int(request.args.get("limit", 100))))
    where, params = "", []
    if request.args.get("updated_since"):
        where = "WHERE COALESCE(updated_at,created_at) >= ?"
        params.append(request.args["updated_since"][:19].replace("T", " "))
    total = conn.execute(f"SELECT COUNT(*) c FROM leads {where}", params).fetchone()["c"]
    rows = conn.execute(f"SELECT * FROM leads {where} ORDER BY id DESC LIMIT ? OFFSET ?",
                        params + [limit, (page - 1) * limit]).fetchall()
    conn.close()
    return jsonify({"ok": True, "data": [_lead_public(r) for r in rows], "total": total})


@nisha_backend_bp.route("/api/v1/leads/check-duplicate")
@api_key_or_login
def v1_check_duplicate():
    digits = re.sub(r"\D", "", request.args.get("phone", ""))
    if digits.startswith("91") and len(digits) == 12: digits = digits[2:]
    conn = db()
    row = conn.execute("SELECT id,assigned_to FROM leads WHERE phone=? ORDER BY id LIMIT 1",
                       (digits,)).fetchone()
    conn.close()
    if row:
        return jsonify({"ok": True, "data": {"exists": True, "lead_id": row["id"],
                        "assigned_to_name": row["assigned_to"] or ""}})
    return jsonify({"ok": True, "data": {"exists": False}})


@nisha_backend_bp.route("/api/v1/leads/<int:lead_id>", methods=["GET", "PATCH"])
@api_key_or_login
def v1_lead(lead_id):
    conn = db()
    row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "lead not found"}), 404
    if request.method == "PATCH":
        b = request.get_json(silent=True) or {}
        for f in ("status", "note", "interest", "budget", "email", "source"):
            if f in b:
                conn.execute(f"UPDATE leads SET {f}=? WHERE id=?", (b[f], lead_id))
        if "assigned_to" in b:
            emp = conn.execute("SELECT * FROM users WHERE id=?", (b["assigned_to"],)).fetchone()
            conn.execute("UPDATE leads SET assigned_to_id=?, assigned_to=? WHERE id=?",
                         (b["assigned_to"], _user_dict(emp)["name"] if emp else None, lead_id))
        conn.execute("UPDATE leads SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (lead_id,))
        conn.commit()
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    conn.close()
    return jsonify({"ok": True, "data": _lead_public(row)})


@nisha_backend_bp.route("/api/v1/employees")
@api_key_or_login
def v1_employees():
    conn = db()
    rows = [_user_dict(r) for r in conn.execute("SELECT * FROM users ORDER BY id")]
    conn.close()
    return jsonify({"ok": True, "data": rows})


@nisha_backend_bp.route("/api/v1/assignment-rules")
@api_key_or_login
def v1_rules():
    conn = db(); rules = _assignment_rules(conn); conn.close()
    return jsonify({"ok": True, "data": rules})


@nisha_backend_bp.route("/api/v1/leads/<int:lead_id>/logs", methods=["GET", "POST"])
@api_key_or_login
def v1_logs(lead_id):
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        cur = conn.execute(
            "INSERT INTO call_logs(lead_id,employee_id,type,note,next_follow_up) VALUES(?,?,?,?,?)",
            (lead_id, b.get("employee_id"), b.get("type", "note"), b.get("note", ""),
             b.get("next_follow_up", "")))
        if b.get("employee_id"):
            _track_action(b["employee_id"], lead_id, b.get("type", "note"), conn=conn)
        conn.commit(); lid = cur.lastrowid; conn.close()
        return jsonify({"ok": True, "data": {"id": lid, "lead_id": lead_id}})
    rows = [dict(r) for r in conn.execute(
        "SELECT id,lead_id,employee_id,type,note,next_follow_up,created_at FROM call_logs "
        "WHERE lead_id=? ORDER BY id DESC", (lead_id,))]
    conn.close()
    return jsonify({"ok": True, "data": rows})


@nisha_backend_bp.route("/api/v1/site-visits", methods=["GET", "POST"])
@api_key_or_login
def v1_site_visits():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        cur = conn.execute(
            "INSERT INTO site_visits(lead_id,employee_id,visit_date,property,status) VALUES(?,?,?,?,?)",
            (b.get("lead_id"), b.get("employee_id"), b.get("visit_at", ""),
             b.get("property", ""), b.get("status", "scheduled")))
        conn.commit(); vid = cur.lastrowid; conn.close()
        return jsonify({"ok": True, "data": {"id": vid}})
    rows = [dict(r) for r in conn.execute("SELECT * FROM site_visits ORDER BY id DESC")]
    conn.close()
    return jsonify({"ok": True, "data": rows})


@nisha_backend_bp.route("/api/v1/site-visits/<int:visit_id>", methods=["PATCH"])
@api_key_or_login
def v1_site_visit_update(visit_id):
    b = request.get_json(silent=True) or {}
    conn = db()
    if "status" in b:
        conn.execute("UPDATE site_visits SET status=? WHERE id=?", (b["status"], visit_id))
        conn.commit()
    row = conn.execute("SELECT * FROM site_visits WHERE id=?", (visit_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"ok": False, "error": "site visit not found"}), 404
    return jsonify({"ok": True, "data": dict(row)})


@nisha_backend_bp.route("/api/v1/actions")
@api_key_or_login
def v1_actions():
    q = "SELECT employee_id,lead_id,action,created_at AS at FROM employee_actions WHERE 1=1"
    params = []
    if request.args.get("employee_id"):
        q += " AND employee_id=?"; params.append(request.args["employee_id"])
    if request.args.get("date"):
        q += " AND date(created_at)=?"; params.append(request.args["date"])
    conn = db()
    rows = [dict(r) for r in conn.execute(q + " ORDER BY id DESC LIMIT 1000", params)]
    conn.close()
    return jsonify({"ok": True, "data": rows})


@nisha_backend_bp.route("/api/v1/inventory")
@api_key_or_login
def v1_inventory():
    page = max(1, int(request.args.get("page", 1)))
    limit = min(500, max(1, int(request.args.get("limit", 100))))
    conn = db()
    total = conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"]
    rows = conn.execute("SELECT * FROM inventory ORDER BY id DESC LIMIT ? OFFSET ?",
                        (limit, (page - 1) * limit)).fetchall()
    conn.close()
    data = [{"id": r["id"], "title": r["title"] or "", "location": r["location"] or "",
             "price": r["price"] or "", "type": r["bhk"] or "",
             "status": r["status"] or "", "updated_at": r["created_at"] or ""} for r in rows]
    return jsonify({"ok": True, "data": data, "total": total})

# ============================================================
# v9 (21 Dec 2026): Watchdog read-only API sync
# Bhuvanesh ne base URL diya: https://crm.nishahomes.com/api/public/v1/data
# Key SIRF server .env mein NISHA_WATCHDOG_KEY se aayegi.
# Key code/pack/group/chat mein kabhi nahi, print bhi nahi hoti.
# Ye sirf PADHTA hai (read-only) - main CRM mein kuch nahi likhta.
# Number masked aata hai (phone_masked + phone_hash), isliye
# synced lead par Call/WhatsApp nahi khulega - screen par saaf
# "masked" dikhega. Poora number mile to wahi lead update hogi.
# ============================================================

WATCHDOG_DEFAULT_URL = "https://crm.nishahomes.com/api/public/v1/data"

def _setting(key, default=""):
    try:
        conn = db(); row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone(); conn.close()
        return row["value"] if row else default
    except Exception:
        return default

def _set_setting(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, str(value)))

def _watchdog_fetch(dataset, updated_since=None, limit=200, max_pages=100):
    key = os.environ.get("NISHA_WATCHDOG_KEY", "").strip()
    if not key:
        raise RuntimeError("NISHA_WATCHDOG_KEY .env mein nahi hai - server par bharo, group/chat mein mat bhejo")
    url = os.environ.get("NISHA_WATCHDOG_URL", WATCHDOG_DEFAULT_URL).strip() or WATCHDOG_DEFAULT_URL
    rows, cursor, server_time = [], None, ""
    for _ in range(max_pages):
        body = {"dataset": dataset, "limit": min(500, max(1, int(limit)))}
        if updated_since: body["updated_since"] = updated_since
        if cursor: body["cursor"] = cursor
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "X-API-Key": key,
            "User-Agent": "Mozilla/5.0 (compatible; NishaHomesCloneCRM/9)"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Watchdog API HTTP {e.code}")
        except urllib.error.URLError as e:
            raise RuntimeError(f"Watchdog API network error: {e.reason}")
        if isinstance(payload, dict) and payload.get("success") is False:
            raise RuntimeError("Watchdog API ne mana kiya: " + str(payload.get("error") or "unknown")[:200])
        data = payload.get("data") if isinstance(payload, dict) else payload
        if isinstance(data, dict): data = data.get(dataset) or []
        data = data or []
        rows.extend(data)
        server_time = server_time or (payload.get("server_time") or "")
        cursor = payload.get("next_cursor")
        if not payload.get("has_more") or not cursor or not data:
            break
    return rows, server_time

def _norm_assigned(name):
    n = (name or "").strip()
    low = n.lower()
    if low.startswith("pooja"): return "Pooja"
    if low in ("minu malik","minoo","meenu","meenu malik","minu"): return "Meenu"
    return n or None

def _import_watchdog_leads(conn, rows, data_as_of):
    added = updated = duplicates = skipped = 0
    for r in rows:
        ext = str(r.get("lead_id") or r.get("id") or "")
        whash = (r.get("phone_hash") or "").strip()
        masked = (r.get("phone_masked") or "").strip()
        full = re.sub(r"\D", "", str(r.get("phone") or ""))
        if full.startswith("91") and len(full) == 12: full = full[2:]
        if len(full) != 10: full = ""
        last4 = full[-4:] if full else re.sub(r"\D", "", masked)[-4:]
        assigned = _norm_assigned(r.get("assigned_to") or r.get("assigned_to_name"))
        vals = (r.get("name") or "", assigned, r.get("status") or r.get("stage") or "Pending",
                r.get("source") or "", r.get("location") or "", r.get("budget") or "",
                r.get("property_type") or "", r.get("lead_type") or "Buying",
                r.get("follow_up_date") or "", masked, data_as_of)
        existing = None
        if ext:
            existing = conn.execute("SELECT id,phone FROM leads WHERE external_id=? AND source_system='watchdog'", (ext,)).fetchone()
        if existing:
            conn.execute("UPDATE leads SET name=?,assigned_to=?,status=?,source=?,location=?,budget=?,"
                         "property_type=?,lead_type=?,followup=?,phone_masked=?,data_as_of=?,"
                         "phone=CASE WHEN ?<>'' THEN ? ELSE phone END, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                         vals + (full, full, existing["id"]))
            updated += 1; continue
        # dedupe: same phone_hash (ya full number) pehle se hai to naya mat banao
        dup = None
        if whash:
            dup = conn.execute("SELECT id FROM leads WHERE phone_hash=?", ("wd:" + whash,)).fetchone()
        if not dup and full:
            _, ph = _phone_parts(full)
            dup = conn.execute("SELECT id FROM leads WHERE phone=? OR phone_hash=?", (full, ph)).fetchone()
        if dup:
            duplicates += 1; continue
        if not ext and not whash and not full:
            skipped += 1; continue
        phash = ("wd:" + whash) if whash else _phone_parts(full)[1]
        conn.execute("INSERT INTO leads(name,phone,phone_last4,phone_hash,assigned_to,status,source,"
                     "location,budget,property_type,lead_type,followup,phone_masked,external_id,"
                     "source_system,data_as_of,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'watchdog',?,CURRENT_TIMESTAMP)",
                     (vals[0], full or None, last4, phash, vals[1], vals[2], vals[3], vals[4],
                      vals[5], vals[6], vals[7], vals[8], masked, ext or None, data_as_of))
        added += 1
    return {"added": added, "updated": updated, "duplicates_skipped": duplicates, "skipped": skipped}

def _import_watchdog_inventory(conn, rows, data_as_of):
    added = updated = duplicates = 0
    for r in rows:
        ext = str(r.get("inventory_id") or r.get("id") or "")
        title = r.get("title") or r.get("property_name") or r.get("name") or ""
        location = r.get("location") or r.get("area") or ""
        price = str(r.get("price") or "Price confirm karna hai")
        bhk = str(r.get("bhk") or r.get("type") or "")
        existing = None
        if ext:
            existing = conn.execute("SELECT id FROM inventory WHERE external_id=? AND source_system='watchdog'", (ext,)).fetchone()
        if not existing and title:
            dup = conn.execute("SELECT id FROM inventory WHERE title=? AND location=?", (title, location)).fetchone()
            if dup: duplicates += 1; continue
        if existing:
            conn.execute("UPDATE inventory SET title=?,location=?,price=?,bhk=?,data_as_of=? WHERE id=?",
                         (title, location, price, bhk, data_as_of, existing["id"])); updated += 1
        else:
            conn.execute("INSERT INTO inventory(title,location,price,bhk,external_id,source_system,data_as_of) "
                         "VALUES(?,?,?,?,?,'watchdog',?)", (title, location, price, bhk, ext or None, data_as_of)); added += 1
    return {"added": added, "updated": updated, "duplicates_skipped": duplicates}

def run_watchdog_sync(updated_since=None, datasets=("leads", "inventory")):
    init_db()
    result = {}
    for ds in datasets:
        rows, server_time = _watchdog_fetch(ds, updated_since=updated_since)
        data_as_of = server_time or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        conn = db()
        if ds == "leads":
            result[ds] = _import_watchdog_leads(conn, rows, data_as_of)
        elif ds == "inventory":
            result[ds] = _import_watchdog_inventory(conn, rows, data_as_of)
        else:
            result[ds] = {"fetched": len(rows)}
        result[ds]["fetched"] = len(rows)
        _set_setting(conn, "data_label", f"Watchdog sync data as of {data_as_of} (number masked)")
        _set_setting(conn, "watchdog_last_sync", data_as_of)
        conn.commit(); conn.close()
    log("watchdog_sync", json.dumps(result)[:300])
    return result

@nisha_backend_bp.route("/api/backend/sync/watchdog", methods=["POST"])
@admin_required
def sync_watchdog():
    b = request.get_json(silent=True) or {}
    datasets = tuple(d for d in (b.get("datasets") or ["leads", "inventory"]) if d in ("leads", "inventory"))
    try:
        result = run_watchdog_sync(updated_since=b.get("updated_since"), datasets=datasets)
    except RuntimeError as e:
        return jsonify({"ok": False, "error": str(e)}), 400
    return jsonify({"ok": True, "sync": result, "data_label": _setting("data_label", "")})

@nisha_backend_bp.route("/api/backend/sync/status")
@login_required
def sync_status():
    conn = db()
    c = {"leads": conn.execute("SELECT COUNT(*) c FROM leads").fetchone()["c"],
         "watchdog_leads": conn.execute("SELECT COUNT(*) c FROM leads WHERE source_system='watchdog'").fetchone()["c"],
         "masked_leads": conn.execute("SELECT COUNT(*) c FROM leads WHERE (phone IS NULL OR phone='') AND phone_masked IS NOT NULL AND phone_masked<>''").fetchone()["c"],
         "inventory": conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"]}
    conn.close()
    return jsonify({"ok": True, "watchdog_configured": bool(os.environ.get("NISHA_WATCHDOG_KEY")),
                    "data_label": _setting("data_label", ""), "last_sync": _setting("watchdog_last_sync", ""), "counts": c})
