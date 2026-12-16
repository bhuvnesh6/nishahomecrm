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
import os
import re
import sqlite3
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
    return jsonify({"ok": True, "pack": "nisha-homes-backend-pack", "version": 4,
                    "database": "ready", "database_outside_project": True,
                    "port": 7899, "setup_done": not _no_users()})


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


@nisha_backend_bp.route("/api/backend/social", methods=["GET", "POST"])
@login_required
def social():
    conn = db()
    if request.method == "POST":
        b = request.get_json(silent=True) or {}
        conn.execute("UPDATE social_connections SET connected=?, handle=? WHERE platform=?",
                     (int(bool(b.get("connected"))), b.get("handle", ""), b.get("platform", "")))
        conn.commit()
    rows = [dict(r) for r in conn.execute("SELECT * FROM social_connections")]
    conn.close()
    return jsonify({"ok": True, "social": rows})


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
