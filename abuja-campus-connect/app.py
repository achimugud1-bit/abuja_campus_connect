"""
ABUJA CAMPUS CONNECT — Phase 1
Profiles, RSVP/Join, Likes, Comments, Categories & Filters, Settings

Run:  python app.py  →  http://127.0.0.1:5001
"""
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_from_directory, Response, abort, g, has_app_context
import sqlite3
import os
import uuid
from datetime import datetime, timedelta, date
from collections import Counter
from flask.sessions import SecureCookieSessionInterface
from werkzeug.middleware.proxy_fix import ProxyFix
import io
import json
import re
import hmac
import hashlib
import secrets
import urllib.request
import urllib.error
import urllib.parse
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

import gamification as gm
import ai_engine as ai
from security import valid_attachment, valid_credentials, verified_image

app = Flask(__name__)
# Behind Render / Railway / Nginx: trust one proxy hop for the real client IP, scheme (https) and host
if os.environ.get("TRUST_PROXY") == "1" or os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("VERCEL"):
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    PERMANENT_SESSION_LIFETIME=timedelta(days=1),
)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# DATA_DIR holds everything that must survive a redeploy (database, uploads, attachments, secret key).
# Locally it's the project folder; on Render point it at the persistent disk (e.g. /var/data).
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)

# Gunicorn boots several workers at the same moment. Hold an exclusive file lock while the first one
# creates the secret key, tables and demo data, so the others wait and then find everything ready
# (otherwise: duplicate-seed crashes and different secret keys per worker → random log-outs).
try:
    import fcntl
    _init_lock = open(os.path.join(DATA_DIR, ".init.lock"), "w")
    fcntl.flock(_init_lock, fcntl.LOCK_EX)
except (ImportError, OSError):      # Windows / read-only FS: single-process dev server, no lock needed
    _init_lock = None
DB_PATH = os.environ.get("DB_PATH", os.path.join(DATA_DIR, "campus.db"))
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads") if os.environ.get("DATA_DIR") else os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
ALLOWED_AVATAR = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_FILES = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt", ".png", ".jpg", ".jpeg", ".zip"}
COVER_DIR = os.path.join(UPLOAD_DIR, "covers")
FILES_DIR = os.path.join(DATA_DIR, "attachments")   # served only through /api/notes/<id>/download
os.makedirs(COVER_DIR, exist_ok=True)
os.makedirs(FILES_DIR, exist_ok=True)
IS_PRODUCTION = bool(os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("VERCEL") or os.environ.get("FLASK_ENV") == "production")


def load_secret_key():
    """Use SECRET_KEY if set; otherwise create a random key once and keep it in DATA_DIR (never a hard-coded key)."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(DATA_DIR, ".secret_key")
    try:
        with open(path) as f:
            key = f.read().strip()
            if len(key) >= 32:
                return key
    except OSError:
        pass
    key = secrets.token_hex(32)
    with open(path, "w") as f:
        f.write(key)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return key


app.secret_key = load_secret_key()
CATEGORIES = ["Academic", "Tech", "Career", "Social", "Sports", "Other"]

# ------------------------------------------------------------------
# DATABASE
# ------------------------------------------------------------------
def get_db():
    # timeout + WAL let several Gunicorn threads read while one writes, without "database is locked" errors
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    if has_app_context():
        # remembered so teardown can close anything an error path forgot (an open write txn locks the DB)
        g.setdefault("_db_conns", []).append(conn)
    return conn


@app.url_defaults
def _static_cache_bust(endpoint, values):
    """url_for('static', filename='js/auth.js') → /static/js/auth.js?v=<mtime>.
    Browsers can reuse a cached JS/CSS file for hours without asking the server; a new ?v= on every
    change guarantees users always run the current code after a deploy."""
    if endpoint == "static" and "filename" in values and "v" not in values:
        try:
            values["v"] = int(os.stat(os.path.join(app.static_folder, values["filename"])).st_mtime)
        except OSError:
            pass


@app.teardown_appcontext
def _close_leaked_connections(_exc):
    for conn in g.pop("_db_conns", []):
        try:
            conn.close()          # no-op if the route already closed it
        except sqlite3.Error:
            pass


def _enable_wal():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.close()


_enable_wal()

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            university TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            bio TEXT DEFAULT '',
            course TEXT DEFAULT '',
            year TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            github TEXT DEFAULT '',
            linkedin TEXT DEFAULT '',
            avatar TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            date TEXT NOT NULL,
            location TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT DEFAULT 'Other',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT DEFAULT 'Academic',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            subject TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT DEFAULT 'Academic',
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS event_rsvps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(event_id, user_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS group_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(group_id, user_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT NOT NULL,
            item_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(item_type, item_id, user_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT NOT NULL,
            item_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()

    count = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
    if count == 0:
        now = datetime.now().isoformat()
        conn.execute(
            "INSERT INTO users (name, email, university, password_hash, bio, course, year, skills, github, linkedin, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("Campus Team", "team@abujacampusconnect.ng", "University of Abuja",
             generate_password_hash("demo1234"),
             "Official community account for Abuja Campus Connect. We share events, study resources and opportunities for students across Abuja.",
             "Computer Science", "Final Year", "Python, Flask, Community Building",
             "https://github.com", "https://linkedin.com", now),
        )
        team_id = conn.execute("SELECT id FROM users WHERE email=?", ("team@abujacampusconnect.ng",)).fetchone()["id"]
        conn.execute("INSERT INTO events (user_id, title, date, location, description, category, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (team_id, "Abuja Tech Career Fair 2026", "Saturday, 20 December 2026", "Eagle Square, Central Area",
                      "Meet recruiters from leading technology companies. Bring your CV and portfolio. Open to all Abuja students.", "Career", now))
        conn.execute("INSERT INTO events (user_id, title, date, location, description, category, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (team_id, "Student Innovation Hackathon", "Friday, 16 January 2027", "University of Abuja, Main Campus",
                      "48-hour hackathon for student developers and designers. Build solutions for campus problems. Prizes for top 3 teams.", "Tech", now))
        conn.execute("INSERT INTO groups (user_id, subject, description, category, created_at) VALUES (?, ?, ?, ?, ?)",
                     (team_id, "Data Structures & Algorithms", "Weekly study sessions every Tuesday and Thursday at 4:00 PM. We cover trees, graphs, dynamic programming and past questions.", "Academic", now))
        conn.execute("INSERT INTO groups (user_id, subject, description, category, created_at) VALUES (?, ?, ?, ?, ?)",
                     (team_id, "Python & Web Development", "Beginner-friendly group for HTML, CSS, JavaScript and Python Flask. Meets Saturdays at 10:00 AM. All levels welcome.", "Tech", now))
        conn.execute("INSERT INTO notes (user_id, title, subject, content, category, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (team_id, "Getting Started with Flask", "Web Development",
                      "Flask is a lightweight Python framework for building web applications. Start with routes, templates and a SQLite database, then add authentication with sessions.", "Tech", now))
        # Seed memberships / likes / comments for demo
        ev1 = conn.execute("SELECT id FROM events ORDER BY id LIMIT 1").fetchone()["id"]
        g1 = conn.execute("SELECT id FROM groups ORDER BY id LIMIT 1").fetchone()["id"]
        n1 = conn.execute("SELECT id FROM notes ORDER BY id LIMIT 1").fetchone()["id"]
        conn.execute("INSERT OR IGNORE INTO event_rsvps (event_id, user_id, created_at) VALUES (?, ?, ?)", (ev1, team_id, now))
        conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, created_at) VALUES (?, ?, ?)", (g1, team_id, now))
        conn.execute("INSERT OR IGNORE INTO likes (item_type, item_id, user_id, created_at) VALUES (?, ?, ?, ?)", ("event", ev1, team_id, now))
        conn.execute("INSERT INTO comments (item_type, item_id, user_id, content, created_at) VALUES (?, ?, ?, ?, ?)",
                     ("event", ev1, team_id, "Looking forward to this! Will bring my portfolio.", now))
        conn.commit()
    conn.close()

init_db()

# ------------------------------------------------------------------
# PHASE 2 SCHEMA (safe to run on old databases)
# ------------------------------------------------------------------
def add_column(conn, table, column, ddl):
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

def migrate_db():
    conn = get_db()
    add_column(conn, "events", "cover", "TEXT DEFAULT ''")
    add_column(conn, "events", "starts_at", "TEXT DEFAULT ''")
    add_column(conn, "notes", "attachment", "TEXT DEFAULT ''")
    add_column(conn, "notes", "attachment_name", "TEXT DEFAULT ''")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            actor_id INTEGER,
            kind TEXT NOT NULL,
            message TEXT NOT NULL,
            link TEXT DEFAULT '',
            is_read INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender_id INTEGER NOT NULL,
            recipient_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT NOT NULL,
            item_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(item_type, item_id, user_id)
        )
    """)
    conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, created_at) SELECT id, user_id, created_at FROM groups")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_msg_pair ON messages(sender_id, recipient_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read)")
    # Give seeded events real calendar dates so "Add to calendar" works
    conn.execute("UPDATE events SET starts_at='2026-12-20T10:00' WHERE title='Abuja Tech Career Fair 2026' AND (starts_at IS NULL OR starts_at='')")
    conn.execute("UPDATE events SET starts_at='2027-01-16T09:00' WHERE title='Student Innovation Hackathon' AND (starts_at IS NULL OR starts_at='')")
    conn.commit()
    conn.close()

migrate_db()

UNIVERSITIES = [
    {"name": "University of Abuja", "short": "UNIABUJA", "students": "40,000+"},
    {"name": "Baze University", "short": "BAZE", "students": "8,000+"},
    {"name": "Nile University of Nigeria", "short": "NILE", "students": "6,000+"},
    {"name": "Veritas University", "short": "VERITAS", "students": "5,000+"},
    {"name": "FCT College of Education", "short": "FCT COE", "students": "4,000+"},
    {"name": "Al-Hikmah University", "short": "AL-HIKMAH", "students": "3,000+"},
]

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    row = conn.execute("SELECT id, name, email, university, bio, course, year, skills, github, linkedin, avatar, role, is_banned, password_hash FROM users WHERE id=?", (uid,)).fetchone()
    conn.close()
    if not row or row["is_banned"] or not hmac.compare_digest(session.get("auth_stamp", ""), auth_stamp(row["password_hash"])):
        session.clear()
        return None
    user = dict(row)
    del user["password_hash"]
    return user

def require_login():
    user = current_user()
    if not user:
        return None, (jsonify({"ok": False, "error": "Please sign in to continue."}), 401)
    return user, None

def auth_stamp(password_hash):
    return hmac.new(app.secret_key.encode(), password_hash.encode(), hashlib.sha256).hexdigest()


def start_session(user_id, password_hash):
    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["auth_stamp"] = auth_stamp(password_hash)


class AdaptiveSessionInterface(SecureCookieSessionInterface):
    def get_cookie_samesite(self, app):
        return "None" if self.get_cookie_partitioned(app) else "Lax"

    def get_cookie_secure(self, app):
        return IS_PRODUCTION or request.is_secure

    def get_cookie_partitioned(self, app):
        return request.is_secure and os.environ.get("CROSS_SITE_COOKIES") == "1"


app.session_interface = AdaptiveSessionInterface()


@app.before_request
def validate_api_request():
    if not request.path.startswith("/api/") or request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return
    if request.path == "/api/payments/webhook":
        return  # Provider HMAC authenticates this server-to-server request.
    origin = request.headers.get("Origin")
    if request.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin != request.host_url.rstrip("/")):
        return jsonify({"ok": False, "error": "Request origin is not allowed."}), 403
    if request.is_json and not isinstance(request.get_json(silent=True), dict):
        return jsonify({"ok": False, "error": "Expected a JSON object."}), 400


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    if response.mimetype == "text/html" or request.path.startswith(("/api/", "/tickets/", "/pay/")):
        response.headers["Cache-Control"] = "no-store"
    return response

def valid_category(cat):
    return cat if cat in CATEGORIES else "Other"

def like_info(conn, item_type, item_id, user_id):
    cnt = conn.execute("SELECT COUNT(*) c FROM likes WHERE item_type=? AND item_id=?", (item_type, item_id)).fetchone()["c"]
    liked = False
    if user_id:
        liked = conn.execute("SELECT 1 FROM likes WHERE item_type=? AND item_id=? AND user_id=?", (item_type, item_id, user_id)).fetchone() is not None
    return cnt, liked

def comment_count(conn, item_type, item_id):
    return conn.execute("SELECT COUNT(*) c FROM comments WHERE item_type=? AND item_id=?", (item_type, item_id)).fetchone()["c"]

# ---------- Phase 2 helpers ----------
def remove_file(folder, name):
    """Delete an uploaded file safely (ignores missing files / path tricks)."""
    if not name:
        return
    path = os.path.realpath(os.path.join(folder, name))
    if path.startswith(os.path.realpath(folder) + os.sep) and os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass
ITEM_TABLES = {"event": ("events", "title"), "group": ("groups", "subject"), "note": ("notes", "title")}

def item_row(conn, item_type, item_id):
    if item_type not in ITEM_TABLES:
        return None
    table, _ = ITEM_TABLES[item_type]
    return conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()

def item_title(row, item_type):
    return row[ITEM_TABLES[item_type][1]] if row else ""

def notify(conn, user_id, actor, kind, message, link=""):
    """Create a notification — never notify people about their own actions."""
    if not user_id or (actor and actor["id"] == user_id):
        return
    conn.execute(
        "INSERT INTO notifications (user_id, actor_id, kind, message, link, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, actor["id"] if actor else None, kind, message, link, datetime.now().isoformat()),
    )

def is_bookmarked(conn, item_type, item_id, user_id):
    if not user_id:
        return False
    return conn.execute("SELECT 1 FROM bookmarks WHERE item_type=? AND item_id=? AND user_id=?",
                        (item_type, item_id, user_id)).fetchone() is not None

def format_event_date(starts_at):
    """'2026-12-20T10:00' -> 'Saturday, 20 December 2026 · 10:00'"""
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(starts_at, fmt)
            text = dt.strftime("%A, %d %B %Y").replace(" 0", " ")
            return text + (dt.strftime(" · %H:%M") if "T" in starts_at else "")
        except ValueError:
            continue
    return None

def parse_event_start(row):
    """Best-effort datetime for calendar export."""
    if row["starts_at"]:
        for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d"):
            try:
                return datetime.strptime(row["starts_at"], fmt), "T" in row["starts_at"]
            except ValueError:
                pass
    text = (row["date"] or "").split("·")[0].strip()
    if "," in text:
        text = text.split(",", 1)[1].strip()
    for fmt in ("%d %B %Y", "%d %b %Y", "%B %d %Y"):
        try:
            return datetime.strptime(text, fmt), False
        except ValueError:
            pass
    return None, False

# ------------------------------------------------------------------
# PAGES
# ------------------------------------------------------------------
@app.route("/")
def home():
    return render_template("index.html", universities=UNIVERSITIES, user=current_user())

@app.route("/login")
def login_page():
    if current_user():
        return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route("/register")
def register_page():
    if current_user():
        return redirect(url_for("dashboard"))
    return render_template("register.html", universities=UNIVERSITIES)

@app.route("/dashboard")
def dashboard():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("dashboard.html", user=user, categories=CATEGORIES, active="dashboard")

@app.route("/messages")
def messages_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("messages.html", user=user, active="messages", start_with=request.args.get("to", type=int) or 0)

@app.route("/internships")
def internships_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("internships.html", user=user, active="internships",
                           modes=INTERNSHIP_MODES, types=INTERNSHIP_TYPES, today=date.today().isoformat())

@app.route("/leaderboard")
def leaderboard_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("leaderboard.html", user=user, active="leaderboard", universities=UNIVERSITIES)

@app.route("/assistant")
def assistant_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("assistant.html", user=user, active="assistant", llm_enabled=bool(AI_API_KEY))

@app.route("/admin")
def admin_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    if not is_admin(user):
        abort(403)
    return render_template("admin.html", user=user, active="admin")

@app.route("/profile/<int:user_id>")
def profile_page(user_id):
    return render_template("profile.html", profile_id=user_id, user=current_user())

@app.route("/settings")
def settings_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("settings.html", user=user)

# ------------------------------------------------------------------
# AUTH API
# ------------------------------------------------------------------
@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    if not all(isinstance(data.get(field), str) for field in ("name", "email", "university", "password")):
        return jsonify({"ok": False, "error": "All fields must be text."}), 400
    name = data["name"].strip()
    email = data["email"].strip().lower()
    university = data["university"].strip()
    password = data["password"]
    if not name or not email or not university or not password:
        return jsonify({"ok": False, "error": "All fields are required."}), 400
    if len(name) < 2 or len(name) > 80:
        return jsonify({"ok": False, "error": "Please enter your full name."}), 400
    if not valid_credentials(email, password) or len(university) > 120:
        return jsonify({"ok": False, "error": "Enter a valid email, university, and a password of 8 to 128 characters."}), 400
    password_hash = generate_password_hash(password)
    try:
        conn = get_db()
        conn.execute(
            "INSERT INTO users (name, email, university, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (name, email, university, password_hash, datetime.now().isoformat()),
        )
        conn.commit()
        uid = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()["id"]
        conn.close()
        start_session(uid, password_hash)
        conn = get_db()
        gm.award(conn, uid, "daily_login", "login:" + date.today().isoformat())
        conn.commit(); conn.close()
        return jsonify({"ok": True, "message": "Account created successfully. Welcome to Abuja Campus Connect."})
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"ok": False, "error": "An account with this email already exists. Please sign in."}), 400

@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = data.get("email", "")
    password = data.get("password", "")
    if not isinstance(email, str) or not isinstance(password, str) or len(email) > 254 or len(password) > 128:
        return jsonify({"ok": False, "error": "Invalid sign-in fields."}), 400
    email = email.strip().lower()
    if login_blocked(email):
        return jsonify({"ok": False, "error": f"Too many failed sign-in attempts. Please wait {LOGIN_WINDOW_MIN} minutes and try again."}), 429
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    conn.close()
    if not row or not check_password_hash(row["password_hash"], password):
        record_login_failure(email)
        return jsonify({"ok": False, "error": "Invalid email or password. Please try again."}), 401
    clear_login_failures(email)
    if row["is_banned"]:
        return jsonify({"ok": False, "error": "This account has been suspended. Contact the Campus Connect team if you think this is a mistake."}), 403
    start_session(row["id"], row["password_hash"])
    conn = get_db()
    points = gm.award(conn, row["id"], "daily_login", "login:" + date.today().isoformat())
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": f"Welcome back, {row['name']}.", "xp": points})

@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"ok": True, "message": "You have been signed out."})

@app.route("/api/me")
def api_me():
    user = current_user()
    if not user:
        return jsonify({"ok": False, "error": "Not signed in"}), 401
    conn = get_db()
    level = gm.level_info(gm.total_xp(conn, user["id"]))
    conn.close()
    return jsonify({"ok": True, "user": user, "level": level})

@app.route("/api/stats")
def api_stats():
    conn = get_db()
    students = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
    events = conn.execute("SELECT COUNT(*) c FROM events").fetchone()["c"]
    groups = conn.execute("SELECT COUNT(*) c FROM groups").fetchone()["c"]
    notes = conn.execute("SELECT COUNT(*) c FROM notes").fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "students": students, "events": events, "groups": groups, "notes": notes, "universities": len(UNIVERSITIES)})

# ------------------------------------------------------------------
# PROFILES & SETTINGS
# ------------------------------------------------------------------
@app.route("/api/users/<int:user_id>")
def api_user_profile(user_id):
    conn = get_db()
    row = conn.execute("SELECT id, name, email, university, bio, course, year, skills, github, linkedin, avatar, created_at FROM users WHERE id=?", (user_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"ok": False, "error": "User not found."}), 404
    profile = dict(row)
    profile["events_count"] = conn.execute("SELECT COUNT(*) c FROM events WHERE user_id=?", (user_id,)).fetchone()["c"]
    profile["groups_count"] = conn.execute("SELECT COUNT(*) c FROM groups WHERE user_id=?", (user_id,)).fetchone()["c"]
    profile["notes_count"] = conn.execute("SELECT COUNT(*) c FROM notes WHERE user_id=?", (user_id,)).fetchone()["c"]
    profile["joined_groups"] = conn.execute("SELECT COUNT(*) c FROM group_members WHERE user_id=?", (user_id,)).fetchone()["c"]
    profile["rsvp_events"] = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE user_id=?", (user_id,)).fetchone()["c"]
    profile["level"] = gm.level_info(gm.total_xp(conn, user_id))
    profile["badges"] = gm.user_badges(conn, user_id)
    profile["rank"] = gm.rank_of(conn, user_id, "all")["rank"]
    profile["role"] = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()["role"]
    conn.close()
    me = current_user()
    profile["is_self"] = bool(me and me["id"] == user_id)
    return jsonify({"ok": True, "profile": profile})

@app.route("/api/profile", methods=["POST"])
def api_update_profile():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    if any(key in data and not isinstance(data[key], str) for key in ("name", "bio", "course", "year", "skills", "github", "linkedin")):
        return jsonify({"ok": False, "error": "Profile fields must be text."}), 400
    name = (data.get("name") or user["name"]).strip()
    bio = (data.get("bio") or "").strip()[:500]
    course = (data.get("course") or "").strip()[:80]
    year = (data.get("year") or "").strip()[:30]
    skills = (data.get("skills") or "").strip()[:300]
    github = (data.get("github") or "").strip()[:200]
    linkedin = (data.get("linkedin") or "").strip()[:200]
    if not 2 <= len(name) <= 80:
        return jsonify({"ok": False, "error": "Please enter your name."}), 400
    conn = get_db()
    conn.execute("UPDATE users SET name=?, bio=?, course=?, year=?, skills=?, github=?, linkedin=? WHERE id=?",
                 (name, bio, course, year, skills, github, linkedin, user["id"]))
    points = gm.award(conn, user["id"], "profile_complete", "profile") if (bio and course and skills) else 0
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Profile updated successfully.", "xp": points})

@app.route("/api/avatar", methods=["POST"])
def api_avatar():
    user, err = require_login()
    if err: return err
    if "avatar" not in request.files:
        return jsonify({"ok": False, "error": "No file uploaded."}), 400
    f = request.files["avatar"]
    if not f.filename:
        return jsonify({"ok": False, "error": "No file selected."}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    image = verified_image(f, ext)
    if image is None:
        return jsonify({"ok": False, "error": "Please upload a PNG or JPG image."}), 400
    filename = f"{user['id']}_{uuid.uuid4().hex[:8]}{ext}"
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as target:
        target.write(image)
    conn = get_db()
    old = conn.execute("SELECT avatar FROM users WHERE id=?", (user["id"],)).fetchone()["avatar"]
    conn.execute("UPDATE users SET avatar=? WHERE id=?", (filename, user["id"]))
    points = gm.award(conn, user["id"], "avatar", "avatar")
    conn.commit(); conn.close()
    if old and old != filename:
        remove_file(UPLOAD_DIR, old)
    return jsonify({"ok": True, "message": "Profile photo updated.", "avatar": filename, "xp": points})

@app.route("/api/password/change", methods=["POST"])
def api_change_password():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    current = data.get("current") or ""
    new = data.get("new") or ""
    if not isinstance(current, str) or not isinstance(new, str) or len(current) > 128 or len(new) > 128:
        return jsonify({"ok": False, "error": "Invalid password fields."}), 400
    conn = get_db()
    row = conn.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    if not row or not check_password_hash(row["password_hash"], current):
        conn.close()
        return jsonify({"ok": False, "error": "Current password is incorrect."}), 400
    if len(new) < 8:
        conn.close()
        return jsonify({"ok": False, "error": "New password must be at least 8 characters."}), 400
    password_hash = generate_password_hash(new)
    conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, user["id"]))
    conn.commit(); conn.close()
    start_session(user["id"], password_hash)
    return jsonify({"ok": True, "message": "Password changed successfully."})

# ------------------------------------------------------------------
# EVENTS + RSVP
# ------------------------------------------------------------------
@app.route("/api/events", methods=["GET", "POST"])
def api_events():
    if request.method == "GET":
        category = request.args.get("category", "").strip()
        q = request.args.get("q", "").strip().lower()
        me = current_user()
        conn = get_db()
        rows = conn.execute("""
            SELECT e.*, u.name as author, u.avatar as author_avatar FROM events e
            JOIN users u ON e.user_id = u.id ORDER BY e.id DESC
        """).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if category and d["category"] != category:
                continue
            if q and q not in json_blob(d).lower():
                continue
            d["rsvp_count"] = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE event_id=?", (d["id"],)).fetchone()["c"]
            d["is_rsvp"] = bool(me and conn.execute("SELECT 1 FROM event_rsvps WHERE event_id=? AND user_id=?", (d["id"], me["id"])).fetchone())
            d["like_count"], d["liked"] = like_info(conn, "event", d["id"], me["id"] if me else None)
            d["comment_count"] = comment_count(conn, "event", d["id"])
            d["is_bookmarked"] = is_bookmarked(conn, "event", d["id"], me["id"] if me else None)
            d.update(event_ticket_info(conn, d, me))
            out.append(d)
        conn.close()
        return jsonify({"ok": True, "events": out, "payments_mode": payments_mode()})
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    starts_at = (data.get("starts_at") or "").strip()
    date = (data.get("date") or "").strip()
    if starts_at:
        formatted = format_event_date(starts_at)
        if not formatted:
            return jsonify({"ok": False, "error": "Please choose a valid event date."}), 400
        date = formatted
    location = (data.get("location") or "").strip()
    description = (data.get("description") or "").strip()
    category = valid_category((data.get("category") or "Other").strip())
    if not title or not date or not location or not description:
        return jsonify({"ok": False, "error": "All event fields are required."}), 400
    try:
        price = int(float(str(data.get("price") or 0).replace(",", "").replace("₦", "").strip() or 0))
        capacity = int(data.get("capacity") or 0)
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Ticket price and capacity must be numbers."}), 400
    if price < 0 or price > MAX_TICKET_PRICE or (0 < price < 100):
        return jsonify({"ok": False, "error": "Ticket price must be free (0) or between ₦100 and ₦1,000,000."}), 400
    if capacity < 0 or capacity > 100000:
        return jsonify({"ok": False, "error": "Capacity must be between 0 (unlimited) and 100,000."}), 400
    conn = get_db()
    cur = conn.execute("INSERT INTO events (user_id, title, date, location, description, category, starts_at, price, capacity, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (user["id"], title, date, location, description, category, starts_at, price, capacity, datetime.now().isoformat()))
    new_id = cur.lastrowid
    points = gm.award(conn, user["id"], "post_event", f"event:{new_id}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Ticketed event published. Students can now buy tickets." if price else "Event published successfully.", "id": new_id, "xp": points})

@app.route("/api/events/<int:item_id>", methods=["DELETE"])
def api_delete_event(item_id):
    return delete_endpoint("event", item_id)

@app.route("/api/events/<int:event_id>/rsvp", methods=["POST", "DELETE"])
def api_rsvp(event_id):
    user, err = require_login()
    if err: return err
    conn = get_db()
    row = conn.execute("SELECT id, user_id, price FROM events WHERE id=?", (event_id,)).fetchone()
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "Event not found."}), 404
    if row["price"] and row["user_id"] != user["id"]:
        # Ticketed events: attendance comes from a paid ticket, not a free RSVP (and can't be undone here)
        conn.close(); return jsonify({"ok": False, "error": "This is a ticketed event. Get a ticket to attend."}), 400
    if request.method == "POST":
        cur = conn.execute("INSERT OR IGNORE INTO event_rsvps (event_id, user_id, created_at) VALUES (?, ?, ?)",
                     (event_id, user["id"], datetime.now().isoformat()))
        points = 0
        if cur.rowcount:
            ev = item_row(conn, "event", event_id)
            notify(conn, ev["user_id"], user, "rsvp", f"{user['name']} is attending your event “{ev['title']}”.", f"/share/event/{event_id}")
            if ev["user_id"] != user["id"]:
                points = gm.award(conn, user["id"], "rsvp", f"event:{event_id}:rsvp")
        conn.commit()
        cnt = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE event_id=?", (event_id,)).fetchone()["c"]
        conn.close()
        return jsonify({"ok": True, "message": "RSVP confirmed. See you there!", "rsvp_count": cnt, "is_rsvp": True, "xp": points})
    conn.execute("DELETE FROM event_rsvps WHERE event_id=? AND user_id=?", (event_id, user["id"]))
    gm.revoke_key(conn, f"event:{event_id}:rsvp", user["id"])
    conn.commit()
    cnt = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE event_id=?", (event_id,)).fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "message": "RSVP removed.", "rsvp_count": cnt, "is_rsvp": False})

# ------------------------------------------------------------------
# GROUPS + JOIN
# ------------------------------------------------------------------
@app.route("/api/groups", methods=["GET", "POST"])
def api_groups():
    if request.method == "GET":
        category = request.args.get("category", "").strip()
        q = request.args.get("q", "").strip().lower()
        me = current_user()
        conn = get_db()
        rows = conn.execute("""
            SELECT g.*, u.name as author, u.avatar as author_avatar FROM groups g
            JOIN users u ON g.user_id = u.id ORDER BY g.id DESC
        """).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if category and d["category"] != category:
                continue
            if q and q not in json_blob(d).lower():
                continue
            d["member_count"] = conn.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (d["id"],)).fetchone()["c"]
            d["is_member"] = bool(me and conn.execute("SELECT 1 FROM group_members WHERE group_id=? AND user_id=?", (d["id"], me["id"])).fetchone())
            d["like_count"], d["liked"] = like_info(conn, "group", d["id"], me["id"] if me else None)
            d["comment_count"] = comment_count(conn, "group", d["id"])
            d["is_bookmarked"] = is_bookmarked(conn, "group", d["id"], me["id"] if me else None)
            out.append(d)
        conn.close()
        return jsonify({"ok": True, "groups": out})
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip()
    description = (data.get("description") or "").strip()
    category = valid_category((data.get("category") or "Academic").strip())
    if not subject or not description:
        return jsonify({"ok": False, "error": "All group fields are required."}), 400
    conn = get_db()
    cur = conn.execute("INSERT INTO groups (user_id, subject, description, category, created_at) VALUES (?, ?, ?, ?, ?)",
                 (user["id"], subject, description, category, datetime.now().isoformat()))
    gid = cur.lastrowid
    conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, created_at) VALUES (?, ?, ?)",
                 (gid, user["id"], datetime.now().isoformat()))
    points = gm.award(conn, user["id"], "post_group", f"group:{gid}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Study group created successfully.", "id": gid, "xp": points})

@app.route("/api/groups/<int:item_id>", methods=["DELETE"])
def api_delete_group(item_id):
    return delete_endpoint("group", item_id)

@app.route("/api/groups/<int:group_id>/join", methods=["POST", "DELETE"])
def api_join_group(group_id):
    user, err = require_login()
    if err: return err
    conn = get_db()
    row = conn.execute("SELECT id FROM groups WHERE id=?", (group_id,)).fetchone()
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "Group not found."}), 404
    if request.method == "POST":
        cur = conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, created_at) VALUES (?, ?, ?)",
                     (group_id, user["id"], datetime.now().isoformat()))
        points = 0
        if cur.rowcount:
            g = item_row(conn, "group", group_id)
            notify(conn, g["user_id"], user, "join", f"{user['name']} joined your study group “{g['subject']}”.", f"/share/group/{group_id}")
            if g["user_id"] != user["id"]:
                points = gm.award(conn, user["id"], "join_group", f"group:{group_id}:join")
        conn.commit()
        cnt = conn.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (group_id,)).fetchone()["c"]
        conn.close()
        return jsonify({"ok": True, "message": "You joined the group.", "member_count": cnt, "is_member": True, "xp": points})
    conn.execute("DELETE FROM group_members WHERE group_id=? AND user_id=?", (group_id, user["id"]))
    gm.revoke_key(conn, f"group:{group_id}:join", user["id"])
    conn.commit()
    cnt = conn.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (group_id,)).fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "message": "You left the group.", "member_count": cnt, "is_member": False})

# ------------------------------------------------------------------
# NOTES
# ------------------------------------------------------------------
@app.route("/api/notes", methods=["GET", "POST"])
def api_notes():
    if request.method == "GET":
        category = request.args.get("category", "").strip()
        q = request.args.get("q", "").strip().lower()
        me = current_user()
        conn = get_db()
        rows = conn.execute("""
            SELECT n.*, u.name as author, u.avatar as author_avatar FROM notes n
            JOIN users u ON n.user_id = u.id ORDER BY n.id DESC
        """).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if category and d["category"] != category:
                continue
            if q and q not in json_blob(d).lower():
                continue
            d["like_count"], d["liked"] = like_info(conn, "note", d["id"], me["id"] if me else None)
            d["comment_count"] = comment_count(conn, "note", d["id"])
            d["is_bookmarked"] = is_bookmarked(conn, "note", d["id"], me["id"] if me else None)
            out.append(d)
        conn.close()
        return jsonify({"ok": True, "notes": out})
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    subject = (data.get("subject") or "").strip()
    content = (data.get("content") or "").strip()
    category = valid_category((data.get("category") or "Academic").strip())
    if not title or not subject or not content:
        return jsonify({"ok": False, "error": "All note fields are required."}), 400
    conn = get_db()
    cur = conn.execute("INSERT INTO notes (user_id, title, subject, content, category, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (user["id"], title, subject, content, category, datetime.now().isoformat()))
    new_id = cur.lastrowid
    points = gm.award(conn, user["id"], "post_note", f"note:{new_id}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Note published successfully.", "id": new_id, "xp": points})

@app.route("/api/notes/<int:item_id>", methods=["DELETE"])
def api_delete_note(item_id):
    return delete_endpoint("note", item_id)

@app.route("/api/likes", methods=["POST"])
def api_like():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    item_type = (data.get("item_type") or "").strip()
    item_id = data.get("item_id")
    if item_type not in ("event", "group", "note") or not item_id:
        return jsonify({"ok": False, "error": "Invalid item."}), 400
    conn = get_db()
    target = item_row(conn, item_type, item_id)
    if not target:
        conn.close(); return jsonify({"ok": False, "error": "Item not found."}), 404
    existing = conn.execute("SELECT id FROM likes WHERE item_type=? AND item_id=? AND user_id=?",
                            (item_type, item_id, user["id"])).fetchone()
    if existing:
        conn.execute("DELETE FROM likes WHERE id=?", (existing["id"],))
        gm.revoke_key(conn, f"{item_type}:{item_id}:like:{user['id']}", target["user_id"])
        liked = False
    else:
        conn.execute("INSERT INTO likes (item_type, item_id, user_id, created_at) VALUES (?, ?, ?, ?)",
                     (item_type, item_id, user["id"], datetime.now().isoformat()))
        liked = True
        if target["user_id"] != user["id"]:   # the AUTHOR earns XP when others like their work
            gm.award(conn, target["user_id"], "like_received", f"{item_type}:{item_id}:like:{user['id']}")
        notify(conn, target["user_id"], user, "like",
               f"{user['name']} liked your {item_type} “{item_title(target, item_type)}”.", f"/share/{item_type}/{item_id}")
    conn.commit()
    cnt = conn.execute("SELECT COUNT(*) c FROM likes WHERE item_type=? AND item_id=?", (item_type, item_id)).fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "liked": liked, "like_count": cnt})

@app.route("/api/comments", methods=["GET", "POST"])
def api_comments():
    if request.method == "GET":
        item_type = request.args.get("item_type", "").strip()
        item_id = request.args.get("item_id", type=int)
        if item_type not in ("event", "group", "note") or not item_id:
            return jsonify({"ok": False, "error": "Invalid item."}), 400
        conn = get_db()
        rows = conn.execute("""
            SELECT c.*, u.name as author, u.avatar as author_avatar FROM comments c
            JOIN users u ON c.user_id = u.id
            WHERE c.item_type=? AND c.item_id=? ORDER BY c.id ASC
        """, (item_type, item_id)).fetchall()
        conn.close()
        return jsonify({"ok": True, "comments": [dict(r) for r in rows]})
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    item_type = (data.get("item_type") or "").strip()
    item_id = data.get("item_id")
    content = (data.get("content") or "").strip()
    if item_type not in ("event", "group", "note") or not item_id or not content:
        return jsonify({"ok": False, "error": "Comment cannot be empty."}), 400
    if len(content) > 500:
        return jsonify({"ok": False, "error": "Comment is too long (max 500 characters)."}), 400
    conn = get_db()
    target = item_row(conn, item_type, item_id)
    if not target:
        conn.close(); return jsonify({"ok": False, "error": "Item not found."}), 404
    cur = conn.execute("INSERT INTO comments (item_type, item_id, user_id, content, created_at) VALUES (?, ?, ?, ?, ?)",
                 (item_type, item_id, user["id"], content, datetime.now().isoformat()))
    points = gm.award(conn, user["id"], "comment", f"{item_type}:{item_id}:comment:{cur.lastrowid}")
    preview = content if len(content) <= 60 else content[:57] + "..."
    notify(conn, target["user_id"], user, "comment",
           f"{user['name']} commented on “{item_title(target, item_type)}”: {preview}", f"/share/{item_type}/{item_id}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Comment posted.", "xp": points})

@app.route("/api/comments/<int:comment_id>", methods=["DELETE"])
def api_delete_comment(comment_id):
    return delete_endpoint("comment", comment_id)

@app.route("/api/notifications")
def api_notifications():
    user, err = require_login()
    if err: return err
    conn = get_db()
    rows = conn.execute("""
        SELECT n.*, u.name AS actor_name, u.avatar AS actor_avatar FROM notifications n
        LEFT JOIN users u ON n.actor_id = u.id
        WHERE n.user_id=? ORDER BY n.id DESC LIMIT 30
    """, (user["id"],)).fetchall()
    unread = conn.execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (user["id"],)).fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "unread": unread, "notifications": [dict(r) for r in rows]})

@app.route("/api/notifications/read", methods=["POST"])
def api_notifications_read():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    conn = get_db()
    if data.get("id"):
        conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (data["id"], user["id"]))
    else:
        conn.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (user["id"],))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Notifications marked as read."})

@app.route("/api/badges")
def api_badges():
    """Lightweight polling endpoint for the bell + messages counters."""
    user = current_user()
    if not user:
        return jsonify({"ok": False}), 401
    conn = get_db()
    n = conn.execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (user["id"],)).fetchone()["c"]
    m = conn.execute("SELECT COUNT(*) c FROM messages WHERE recipient_id=? AND is_read=0", (user["id"],)).fetchone()["c"]
    conn.close()
    return jsonify({"ok": True, "notifications": n, "messages": m})

# ==================================================================
# PHASE 2 — DIRECT MESSAGING
# ==================================================================
@app.route("/api/people")
def api_people():
    user, err = require_login()
    if err: return err
    q = request.args.get("q", "").strip().lower()
    conn = get_db()
    rows = conn.execute("SELECT id, name, university, course, avatar FROM users WHERE id != ? AND is_banned = 0 ORDER BY name", (user["id"],)).fetchall()
    conn.close()
    people = [dict(r) for r in rows if not q or q in (r["name"] + " " + r["university"] + " " + (r["course"] or "")).lower()]
    return jsonify({"ok": True, "people": people[:30]})

@app.route("/api/conversations")
def api_conversations():
    user, err = require_login()
    if err: return err
    me = user["id"]
    conn = get_db()
    rows = conn.execute("""
        SELECT CASE WHEN sender_id=? THEN recipient_id ELSE sender_id END AS partner_id, MAX(id) AS last_id
        FROM messages WHERE sender_id=? OR recipient_id=?
        GROUP BY partner_id ORDER BY last_id DESC
    """, (me, me, me)).fetchall()
    out = []
    for r in rows:
        partner = conn.execute("SELECT id, name, university, avatar FROM users WHERE id=?", (r["partner_id"],)).fetchone()
        if not partner:
            continue
        last = conn.execute("SELECT content, sender_id, created_at FROM messages WHERE id=?", (r["last_id"],)).fetchone()
        unread = conn.execute("SELECT COUNT(*) c FROM messages WHERE sender_id=? AND recipient_id=? AND is_read=0",
                              (r["partner_id"], me)).fetchone()["c"]
        out.append({**dict(partner), "last_message": last["content"], "last_from_me": last["sender_id"] == me,
                    "last_at": last["created_at"], "unread": unread})
    conn.close()
    return jsonify({"ok": True, "conversations": out})

@app.route("/api/messages/<int:other_id>", methods=["GET", "POST"])
def api_messages(other_id):
    user, err = require_login()
    if err: return err
    me = user["id"]
    if other_id == me:
        return jsonify({"ok": False, "error": "You cannot message yourself."}), 400
    conn = get_db()
    other = conn.execute("SELECT id, name, university, avatar FROM users WHERE id=?", (other_id,)).fetchone()
    if not other:
        conn.close(); return jsonify({"ok": False, "error": "User not found."}), 404
    if request.method == "POST":
        content = ((request.get_json(silent=True) or {}).get("content") or "").strip()
        if not content:
            conn.close(); return jsonify({"ok": False, "error": "Message cannot be empty."}), 400
        if len(content) > 1000:
            conn.close(); return jsonify({"ok": False, "error": "Message is too long (max 1000 characters)."}), 400
        conn.execute("INSERT INTO messages (sender_id, recipient_id, content, created_at) VALUES (?, ?, ?, ?)",
                     (me, other_id, content, datetime.now().isoformat()))
        conn.commit(); conn.close()
        return jsonify({"ok": True, "message": "Message sent."})
    after = request.args.get("after", type=int) or 0
    rows = conn.execute("""
        SELECT id, sender_id, recipient_id, content, is_read, created_at FROM messages
        WHERE id > ? AND ((sender_id=? AND recipient_id=?) OR (sender_id=? AND recipient_id=?))
        ORDER BY id ASC LIMIT 200
    """, (after, me, other_id, other_id, me)).fetchall()
    conn.execute("UPDATE messages SET is_read=1 WHERE sender_id=? AND recipient_id=? AND is_read=0", (other_id, me))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "partner": dict(other), "messages": [dict(r) for r in rows]})

# ==================================================================
# PHASE 2 — EVENT COVERS & NOTE ATTACHMENTS
# ==================================================================
def _owned(conn, table, item_id, user):
    row = conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
    if not row:
        return None, (jsonify({"ok": False, "error": "Item not found."}), 404)
    if row["user_id"] != user["id"]:
        return None, (jsonify({"ok": False, "error": "You can only change your own posts."}), 403)
    return row, None

@app.route("/api/events/<int:event_id>/cover", methods=["POST"])
def api_event_cover(event_id):
    user, err = require_login()
    if err: return err
    f = request.files.get("cover")
    if not f or not f.filename:
        return jsonify({"ok": False, "error": "Please choose an image."}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    image = verified_image(f, ext)
    if image is None:
        return jsonify({"ok": False, "error": "Cover must be a PNG, JPG or WEBP image."}), 400
    conn = get_db()
    row, e = _owned(conn, "events", event_id, user)
    if e:
        conn.close(); return e
    name = f"{event_id}_{uuid.uuid4().hex[:10]}{ext}"
    with open(os.path.join(COVER_DIR, name), "wb") as target:
        target.write(image)
    conn.execute("UPDATE events SET cover=? WHERE id=?", (f"covers/{name}", event_id))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Cover image added.", "cover": f"covers/{name}"})

@app.route("/api/notes/<int:note_id>/attachment", methods=["POST"])
def api_note_attachment(note_id):
    user, err = require_login()
    if err: return err
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok": False, "error": "Please choose a file."}), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ALLOWED_FILES or not valid_attachment(f, ext):
        return jsonify({"ok": False, "error": "Allowed files: PDF, Word, PowerPoint, Excel, TXT, images, ZIP."}), 400
    conn = get_db()
    row, e = _owned(conn, "notes", note_id, user)
    if e:
        conn.close(); return e
    stored = f"{note_id}_{uuid.uuid4().hex}{ext}"
    f.save(os.path.join(FILES_DIR, stored))
    original = secure_filename(f.filename) or f"attachment{ext}"
    remove_file(FILES_DIR, row["attachment"])          # replacing an old file? delete it
    conn.execute("UPDATE notes SET attachment=?, attachment_name=? WHERE id=?", (stored, original, note_id))
    points = gm.award(conn, user["id"], "note_attachment", f"note:{note_id}:file")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "File attached.", "attachment_name": original, "xp": points})

@app.route("/api/notes/<int:note_id>/download")
def api_note_download(note_id):
    conn = get_db()
    row = conn.execute("SELECT attachment, attachment_name FROM notes WHERE id=?", (note_id,)).fetchone()
    conn.close()
    if not row or not row["attachment"]:
        abort(404)
    return send_from_directory(FILES_DIR, row["attachment"], as_attachment=True, download_name=row["attachment_name"])

@app.errorhandler(413)
def too_large(_e):
    return jsonify({"ok": False, "error": "File is too large. Maximum size is 5 MB."}), 413

# ==================================================================
# PHASE 2 — BOOKMARKS
# ==================================================================
@app.route("/api/bookmarks", methods=["GET", "POST"])
def api_bookmarks():
    user, err = require_login()
    if err: return err
    conn = get_db()
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        item_type = (data.get("item_type") or "").strip()
        item_id = data.get("item_id")
        if not item_row(conn, item_type, item_id):
            conn.close(); return jsonify({"ok": False, "error": "Item not found."}), 404
        existing = conn.execute("SELECT id FROM bookmarks WHERE item_type=? AND item_id=? AND user_id=?",
                                (item_type, item_id, user["id"])).fetchone()
        if existing:
            conn.execute("DELETE FROM bookmarks WHERE id=?", (existing["id"],))
            saved, msg = False, "Removed from saved."
        else:
            conn.execute("INSERT INTO bookmarks (item_type, item_id, user_id, created_at) VALUES (?, ?, ?, ?)",
                         (item_type, item_id, user["id"], datetime.now().isoformat()))
            saved, msg = True, "Saved for later."
        conn.commit(); conn.close()
        return jsonify({"ok": True, "saved": saved, "message": msg})
    rows = conn.execute("SELECT * FROM bookmarks WHERE user_id=? ORDER BY id DESC", (user["id"],)).fetchall()
    items = []
    for b in rows:
        r = item_row(conn, b["item_type"], b["item_id"])
        if not r:
            continue
        subtitle = {"event": lambda: f"{r['date']} · {r['location']}",
                    "group": lambda: r["category"] or "Study group",
                    "note": lambda: r["subject"]}[b["item_type"]]()
        items.append({"item_type": b["item_type"], "item_id": b["item_id"], "title": item_title(r, b["item_type"]),
                      "subtitle": subtitle, "category": r["category"], "link": f"/share/{b['item_type']}/{b['item_id']}"})
    conn.close()
    return jsonify({"ok": True, "bookmarks": items})

# ==================================================================
# PHASE 2 — PUBLIC SHARE PAGES + CALENDAR EXPORT
# ==================================================================
@app.route("/share/<item_type>/<int:item_id>")
def share_page(item_type, item_id):
    conn = get_db()
    row = item_row(conn, item_type, item_id)
    if not row:
        conn.close(); abort(404)
    item = dict(row)
    author = conn.execute("SELECT id, name, university, avatar FROM users WHERE id=?", (row["user_id"],)).fetchone()
    item["like_count"] = conn.execute("SELECT COUNT(*) c FROM likes WHERE item_type=? AND item_id=?", (item_type, item_id)).fetchone()["c"]
    item["comment_count"] = comment_count(conn, item_type, item_id)
    if item_type == "event":
        item["rsvp_count"] = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE event_id=?", (item_id,)).fetchone()["c"]
    if item_type == "group":
        item["member_count"] = conn.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (item_id,)).fetchone()["c"]
    comments = conn.execute("""
        SELECT c.content, c.created_at, u.name AS author, u.id AS user_id FROM comments c
        JOIN users u ON c.user_id=u.id WHERE c.item_type=? AND c.item_id=? ORDER BY c.id DESC LIMIT 5
    """, (item_type, item_id)).fetchall()
    conn.close()
    title = item_title(row, item_type)
    summary = item.get("description") or item.get("content") or ""
    return render_template("share.html", item=item, item_type=item_type, title=title,
                           summary=summary[:180], author=dict(author) if author else None,
                           comments=[dict(c) for c in comments], user=current_user(),
                           share_url=request.url)

def _ics_escape(text):
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

@app.route("/api/events/<int:event_id>/calendar.ics")
def api_event_ics(event_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    conn.close()
    if not row:
        abort(404)
    start, has_time = parse_event_start(row)
    if not start:
        return jsonify({"ok": False, "error": "This event does not have a calendar date."}), 400
    if has_time:
        dtstart = "DTSTART;TZID=Africa/Lagos:" + start.strftime("%Y%m%dT%H%M%S")
        dtend = "DTEND;TZID=Africa/Lagos:" + (start + timedelta(hours=2)).strftime("%Y%m%dT%H%M%S")
    else:
        dtstart = "DTSTART;VALUE=DATE:" + start.strftime("%Y%m%d")
        dtend = "DTEND;VALUE=DATE:" + (start + timedelta(days=1)).strftime("%Y%m%d")
    ics = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Abuja Campus Connect//Events//EN", "CALSCALE:GREGORIAN",
        "BEGIN:VEVENT",
        f"UID:event-{event_id}@abujacampusconnect.ng",
        "DTSTAMP:" + datetime.utcnow().strftime("%Y%m%dT%H%M%SZ"),
        dtstart, dtend,
        "SUMMARY:" + _ics_escape(row["title"]),
        "LOCATION:" + _ics_escape(row["location"]),
        "DESCRIPTION:" + _ics_escape(row["description"]),
        "END:VEVENT", "END:VCALENDAR", "",
    ])
    filename = secure_filename(row["title"]) or "event"
    return Response(ics, mimetype="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="{filename}.ics"'})

# ==================================================================
# PHASE 2 — TRENDING & RECOMMENDATIONS
# ==================================================================
@app.route("/api/trending")
def api_trending():
    me = current_user()
    conn = get_db()
    week_ago = (datetime.now() - timedelta(days=7)).isoformat()
    scored = []
    for item_type, (table, title_col) in ITEM_TABLES.items():
        for r in conn.execute(f"SELECT * FROM {table}").fetchall():
            likes = conn.execute("SELECT COUNT(*) c FROM likes WHERE item_type=? AND item_id=?", (item_type, r["id"])).fetchone()["c"]
            comments = comment_count(conn, item_type, r["id"])
            extra = 0
            if item_type == "event":
                extra = conn.execute("SELECT COUNT(*) c FROM event_rsvps WHERE event_id=?", (r["id"],)).fetchone()["c"]
            elif item_type == "group":
                extra = conn.execute("SELECT COUNT(*) c FROM group_members WHERE group_id=?", (r["id"],)).fetchone()["c"]
            score = likes * 2 + comments * 3 + extra * 2
            if r["created_at"] >= week_ago:
                score = score * 1.5 + 1      # fresh content gets a boost
            scored.append({"item_type": item_type, "item_id": r["id"], "title": r[title_col],
                           "category": r["category"], "likes": likes, "comments": comments, "extra": extra,
                           "score": round(score, 1), "link": f"/share/{item_type}/{r['id']}"})
    scored.sort(key=lambda x: (x["score"], x["item_id"]), reverse=True)

    suggested = []
    if me:
        uni = me["university"]
        groups = conn.execute("""
            SELECT g.id, g.subject AS title, g.category, u.university FROM groups g JOIN users u ON g.user_id=u.id
            WHERE g.user_id != ? AND g.id NOT IN (SELECT group_id FROM group_members WHERE user_id=?) ORDER BY g.id DESC
        """, (me["id"], me["id"])).fetchall()
        events = conn.execute("""
            SELECT e.id, e.title, e.category, e.date, u.university FROM events e JOIN users u ON e.user_id=u.id
            WHERE e.user_id != ? AND e.id NOT IN (SELECT event_id FROM event_rsvps WHERE user_id=?) ORDER BY e.id DESC
        """, (me["id"], me["id"])).fetchall()
        pool = [{"item_type": "group", "item_id": g["id"], "title": g["title"], "category": g["category"],
                 "reason": "From your university" if g["university"] == uni else "Popular study group",
                 "same": g["university"] == uni} for g in groups]
        pool += [{"item_type": "event", "item_id": e["id"], "title": e["title"], "category": e["category"],
                  "reason": "Event at your university" if e["university"] == uni else e["date"],
                  "same": e["university"] == uni} for e in events]
        pool.sort(key=lambda x: x["same"], reverse=True)
        suggested = pool[:4]
    conn.close()
    return jsonify({"ok": True, "trending": scored[:5], "suggested": suggested})

# ==================================================================
# PHASE 3 — SHARED HELPERS
# ==================================================================
CONTENT_TABLES = {**ITEM_TABLES, "internship": ("internships", "title")}
INTERNSHIP_MODES = ["On-site", "Hybrid", "Remote"]
INTERNSHIP_TYPES = ["Internship", "SIWES", "Part-time", "Graduate trainee"]
APP_STAGES = ["Applied", "Reviewing", "Interview", "Offer", "Rejected"]
ALLOWED_CV = {".pdf", ".doc", ".docx"}
REPORT_REASONS = ["Spam", "Inappropriate", "Misleading", "Harassment", "Other"]

AI_API_KEY = os.environ.get("AI_API_KEY", "").strip()
AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.environ.get("AI_MODEL", "gpt-4o-mini")
AI_RATE_LIMIT = (20, 5)   # max 20 questions per 5 minutes per student


def is_admin(user):
    return bool(user and user.get("role") == "admin")


def require_admin():
    user = current_user()
    if not user:
        return None, (jsonify({"ok": False, "error": "Please sign in to continue."}), 401)
    if not is_admin(user):
        return None, (jsonify({"ok": False, "error": "Admins only."}), 403)
    return user, None


def log_admin(conn, admin, action, target):
    conn.execute("INSERT INTO admin_log (admin_id, action, target, created_at) VALUES (?, ?, ?, ?)",
                 (admin["id"], action, target[:200], datetime.now().isoformat()))


def content_row(conn, item_type, item_id):
    if item_type == "comment":
        return conn.execute("SELECT * FROM comments WHERE id=?", (item_id,)).fetchone()
    if item_type not in CONTENT_TABLES:
        return None
    return conn.execute(f"SELECT * FROM {CONTENT_TABLES[item_type][0]} WHERE id=?", (item_id,)).fetchone()


def content_title(row, item_type):
    if not row:
        return "[deleted]"
    if item_type == "comment":
        text = row["content"]
        return text if len(text) <= 70 else text[:67] + "..."
    return row[CONTENT_TABLES[item_type][1]]


def delete_content(conn, item_type, item_id):
    """Delete a post and everything attached to it: files, likes, comments, saves, applications, XP, reports."""
    row = content_row(conn, item_type, item_id)
    if not row:
        return False
    if item_type == "comment":
        conn.execute("DELETE FROM comments WHERE id=?", (item_id,))
        gm.revoke_key(conn, f"{row['item_type']}:{row['item_id']}:comment:{item_id}")
    else:
        if item_type == "event":
            remove_file(UPLOAD_DIR, row["cover"])
            conn.execute("DELETE FROM event_rsvps WHERE event_id=?", (item_id,))
        elif item_type == "group":
            conn.execute("DELETE FROM group_members WHERE group_id=?", (item_id,))
        elif item_type == "note":
            remove_file(FILES_DIR, row["attachment"])
        elif item_type == "internship":
            for a in conn.execute("SELECT cv FROM applications WHERE internship_id=?", (item_id,)).fetchall():
                remove_file(FILES_DIR, a["cv"])
            conn.execute("DELETE FROM applications WHERE internship_id=?", (item_id,))
        conn.execute(f"DELETE FROM {CONTENT_TABLES[item_type][0]} WHERE id=?", (item_id,))
        for table in ("likes", "comments", "bookmarks"):
            conn.execute(f"DELETE FROM {table} WHERE item_type=? AND item_id=?", (item_type, item_id))
        gm.revoke_item(conn, item_type, item_id)
    conn.execute("UPDATE reports SET status='resolved' WHERE item_type=? AND item_id=? AND status='open'", (item_type, item_id))
    return True


def delete_endpoint(item_type, item_id):
    """Owners can delete their own content; admins can delete anything (and the author is told why)."""
    user, err = require_login()
    if err: return err
    conn = get_db()
    row = content_row(conn, item_type, item_id)
    label = {"event": "Event", "group": "Study group", "note": "Note", "internship": "Internship", "comment": "Comment"}[item_type]
    if not row:
        conn.close(); return jsonify({"ok": False, "error": f"{label} not found."}), 404
    own = row["user_id"] == user["id"]
    if not own and not is_admin(user):
        conn.close(); return jsonify({"ok": False, "error": f"You can only delete your own {label.lower()}s."}), 403
    if item_type == "event" and own and not is_admin(user) and \
            conn.execute("SELECT 1 FROM tickets WHERE event_id=? AND status='paid' LIMIT 1", (item_id,)).fetchone():
        conn.close()
        return jsonify({"ok": False, "error": "This event has paid tickets, so it can't be deleted. Contact an admin to arrange refunds."}), 400
    title = content_title(row, item_type)
    delete_content(conn, item_type, item_id)
    if not own:
        notify(conn, row["user_id"], user, "moderation", f"A moderator removed your {label.lower()} “{title}” for breaking community guidelines.", "")
        log_admin(conn, user, f"Deleted {item_type}", f"#{item_id} {title}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": f"{label} deleted."})


@app.errorhandler(403)
def forbidden(_e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "You don't have permission to do that."}), 403
    return render_template("error.html", code=403, title="Admins only",
                           message="You don't have permission to view this page.", user=current_user()), 403


@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Not found."}), 404
    return render_template("error.html", code=404, title="Page not found",
                           message="The page you're looking for doesn't exist, or it was removed.", user=current_user()), 404


@app.context_processor
def inject_gamification():
    uid = session.get("user_id")
    if not uid:
        return {}
    conn = get_db()
    row = conn.execute("SELECT role FROM users WHERE id=?", (uid,)).fetchone()
    level = gm.level_info(gm.total_xp(conn, uid))
    conn.close()
    return {"me_level": level, "me_is_admin": bool(row and row["role"] == "admin")}


# ==================================================================
# PHASE 3 — INTERNSHIP BOARD
# ==================================================================
def internship_view(conn, r, me):
    d = dict(r)
    try:
        days_left = (datetime.strptime(d["deadline"], "%Y-%m-%d").date() - date.today()).days
    except (TypeError, ValueError):
        days_left = None
    d["days_left"] = days_left
    d["is_open"] = d["status"] == "open" and (days_left is None or days_left >= 0)
    d["applicant_count"] = conn.execute("SELECT COUNT(*) c FROM applications WHERE internship_id=?", (d["id"],)).fetchone()["c"]
    d["requirements_list"] = [ln.strip(" -•\t") for ln in (d.get("requirements") or "").splitlines() if ln.strip(" -•\t")]
    d["skills_list"] = [s.strip() for s in (d.get("skills") or "").split(",") if s.strip()]
    d["is_mine"] = bool(me and me["id"] == d["user_id"])
    d["my_status"] = None
    d["match"] = None
    if me:
        a = conn.execute("SELECT status FROM applications WHERE internship_id=? AND user_id=?", (d["id"], me["id"])).fetchone()
        d["my_status"] = a["status"] if a else None
        d["match"] = ai.skill_match(me.get("skills") or "", d.get("skills") or "")
    return d


INTERNSHIP_SELECT = """SELECT i.*, u.name AS poster_name, u.university AS poster_university
                       FROM internships i JOIN users u ON u.id = i.user_id"""


@app.route("/api/internships", methods=["GET", "POST"])
def api_internships():
    me = current_user()
    if request.method == "GET":
        q = request.args.get("q", "").strip().lower()
        mode = request.args.get("mode", "").strip()
        itype = request.args.get("type", "").strip()
        sort = request.args.get("sort", "newest")
        include_closed = request.args.get("closed") == "1"
        conn = get_db()
        rows = conn.execute(INTERNSHIP_SELECT + " ORDER BY i.featured DESC, i.id DESC").fetchall()
        items = []
        for r in rows:
            d = internship_view(conn, r, me)
            if not include_closed and not d["is_open"]:
                continue
            if mode and d["mode"] != mode:
                continue
            if itype and d["type"] != itype:
                continue
            if q and q not in " ".join(str(d.get(k) or "") for k in ("title", "company", "location", "skills", "description")).lower():
                continue
            items.append(d)
        conn.close()
        if sort == "deadline":
            items.sort(key=lambda d: (d["days_left"] if d["days_left"] is not None else 9999))
        elif sort == "match" and me:
            items.sort(key=lambda d: -(d["match"] or {}).get("percent", 0))
        return jsonify({"ok": True, "internships": items, "modes": INTERNSHIP_MODES, "types": INTERNSHIP_TYPES})

    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    f = {k: (data.get(k) or "").strip() for k in
         ("company", "title", "location", "mode", "type", "stipend", "deadline", "description", "requirements", "skills")}
    if not (2 <= len(f["company"]) <= 80):
        return jsonify({"ok": False, "error": "Please enter the company name."}), 400
    if not (3 <= len(f["title"]) <= 100):
        return jsonify({"ok": False, "error": "Please enter the role title."}), 400
    if not (2 <= len(f["location"]) <= 80):
        return jsonify({"ok": False, "error": "Please enter a location, e.g. Wuse II, Abuja."}), 400
    if f["mode"] not in INTERNSHIP_MODES or f["type"] not in INTERNSHIP_TYPES:
        return jsonify({"ok": False, "error": "Please choose a work mode and type."}), 400
    try:
        deadline = datetime.strptime(f["deadline"], "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"ok": False, "error": "Please choose an application deadline."}), 400
    if deadline < date.today() or deadline > date.today() + timedelta(days=365):
        return jsonify({"ok": False, "error": "The deadline must be between today and one year from now."}), 400
    if len(f["description"]) < 30:
        return jsonify({"ok": False, "error": "Please describe the role in at least 30 characters."}), 400
    if not f["skills"]:
        return jsonify({"ok": False, "error": "Add at least one required skill (comma separated)."}), 400
    conn = get_db()
    cur = conn.execute("""INSERT INTO internships (user_id, company, title, location, mode, type, stipend, deadline,
                          description, requirements, skills, status, featured, created_at)
                          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', 0, ?)""",
                       (user["id"], f["company"], f["title"], f["location"], f["mode"], f["type"],
                        f["stipend"][:60] or "Not stated", f["deadline"], f["description"][:3000],
                        f["requirements"][:2000], f["skills"][:300], datetime.now().isoformat()))
    new_id = cur.lastrowid
    points = gm.award(conn, user["id"], "post_internship", f"internship:{new_id}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Internship posted. Students can apply now.", "id": new_id, "xp": points})


@app.route("/api/internships/<int:iid>", methods=["GET", "PATCH", "DELETE"])
def api_internship(iid):
    if request.method == "DELETE":
        return delete_endpoint("internship", iid)
    conn = get_db()
    r = conn.execute(INTERNSHIP_SELECT + " WHERE i.id=?", (iid,)).fetchone()
    if not r:
        conn.close(); return jsonify({"ok": False, "error": "Internship not found."}), 404
    if request.method == "GET":
        d = internship_view(conn, r, current_user())
        conn.close()
        return jsonify({"ok": True, "internship": d})
    user, err = require_login()
    if err:
        conn.close(); return err
    if r["user_id"] != user["id"] and not is_admin(user):
        conn.close(); return jsonify({"ok": False, "error": "Only the poster can change this internship."}), 403
    status = ((request.get_json(silent=True) or {}).get("status") or "").strip()
    if status not in ("open", "closed"):
        conn.close(); return jsonify({"ok": False, "error": "Status must be open or closed."}), 400
    conn.execute("UPDATE internships SET status=? WHERE id=?", (status, iid))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Applications reopened." if status == "open" else "Applications closed."})


@app.route("/api/internships/<int:iid>/apply", methods=["POST", "DELETE"])
def api_apply(iid):
    user, err = require_login()
    if err: return err
    conn = get_db()
    r = conn.execute("SELECT * FROM internships WHERE id=?", (iid,)).fetchone()
    if not r:
        conn.close(); return jsonify({"ok": False, "error": "Internship not found."}), 404

    if request.method == "DELETE":
        a = conn.execute("SELECT * FROM applications WHERE internship_id=? AND user_id=?", (iid, user["id"])).fetchone()
        if not a:
            conn.close(); return jsonify({"ok": False, "error": "You haven't applied for this role."}), 404
        if a["status"] not in ("Applied", "Reviewing"):
            conn.close(); return jsonify({"ok": False, "error": f"You can't withdraw at the “{a['status']}” stage. Message the poster instead."}), 400
        remove_file(FILES_DIR, a["cv"])
        conn.execute("DELETE FROM applications WHERE id=?", (a["id"],))
        gm.revoke_key(conn, f"internship:{iid}:apply", user["id"])
        conn.commit(); conn.close()
        return jsonify({"ok": True, "message": "Application withdrawn."})

    view = internship_view(conn, r, user)
    if view["is_mine"]:
        conn.close(); return jsonify({"ok": False, "error": "You can't apply to your own posting."}), 400
    if not view["is_open"]:
        conn.close(); return jsonify({"ok": False, "error": "Applications for this role are closed."}), 400
    if view["my_status"]:
        conn.close(); return jsonify({"ok": False, "error": "You've already applied for this role."}), 400
    cover = (request.form.get("cover_letter") or "").strip()
    portfolio = (request.form.get("portfolio") or "").strip()
    if len(cover) < 40:
        conn.close(); return jsonify({"ok": False, "error": "Write a short cover note (at least 40 characters) on why you're a good fit."}), 400
    if len(cover) > 2000:
        conn.close(); return jsonify({"ok": False, "error": "Cover note is too long (max 2000 characters)."}), 400
    if portfolio and not portfolio.startswith(("http://", "https://")):
        conn.close(); return jsonify({"ok": False, "error": "Portfolio link should start with https://"}), 400
    cv_stored, cv_name = "", ""
    cv = request.files.get("cv")
    if cv and cv.filename:
        ext = os.path.splitext(cv.filename)[1].lower()
        if ext not in ALLOWED_CV or not valid_attachment(cv, ext):
            conn.close(); return jsonify({"ok": False, "error": "CV must be a PDF or Word document."}), 400
        cv_stored = f"cv_{iid}_{user['id']}_{uuid.uuid4().hex[:10]}{ext}"
        cv.save(os.path.join(FILES_DIR, cv_stored))
        cv_name = secure_filename(cv.filename) or f"CV{ext}"
    now = datetime.now().isoformat()
    conn.execute("""INSERT INTO applications (internship_id, user_id, cover_letter, portfolio, cv, cv_name, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'Applied', ?, ?)""",
                 (iid, user["id"], cover, portfolio[:200], cv_stored, cv_name, now, now))
    notify(conn, r["user_id"], user, "application", f"{user['name']} applied for “{r['title']}” at {r['company']}.",
           f"/internships?tab=posted&id={iid}")
    points = gm.award(conn, user["id"], "apply_internship", f"internship:{iid}:apply")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Application sent! Track it under My applications.", "xp": points})


@app.route("/api/applications/mine")
def api_my_applications():
    user, err = require_login()
    if err: return err
    conn = get_db()
    rows = conn.execute("""
        SELECT a.id, a.internship_id, a.status, a.created_at, a.updated_at, a.cv_name, a.portfolio,
               i.title, i.company, i.location, i.mode, i.type, i.deadline, i.stipend
        FROM applications a JOIN internships i ON i.id = a.internship_id
        WHERE a.user_id=? ORDER BY a.updated_at DESC
    """, (user["id"],)).fetchall()
    conn.close()
    return jsonify({"ok": True, "applications": [dict(r) for r in rows], "stages": APP_STAGES})


@app.route("/api/internships/mine")
def api_my_postings():
    user, err = require_login()
    if err: return err
    conn = get_db()
    rows = conn.execute(INTERNSHIP_SELECT + " WHERE i.user_id=? ORDER BY i.id DESC", (user["id"],)).fetchall()
    out = []
    for r in rows:
        d = internship_view(conn, r, user)
        counts = {s: 0 for s in APP_STAGES}
        for c in conn.execute("SELECT status, COUNT(*) n FROM applications WHERE internship_id=? GROUP BY status", (r["id"],)).fetchall():
            counts[c["status"]] = c["n"]
        d["stage_counts"] = counts
        out.append(d)
    conn.close()
    return jsonify({"ok": True, "postings": out})


@app.route("/api/internships/<int:iid>/applicants")
def api_applicants(iid):
    user, err = require_login()
    if err: return err
    conn = get_db()
    r = conn.execute("SELECT * FROM internships WHERE id=?", (iid,)).fetchone()
    if not r:
        conn.close(); return jsonify({"ok": False, "error": "Internship not found."}), 404
    if r["user_id"] != user["id"] and not is_admin(user):
        conn.close(); return jsonify({"ok": False, "error": "Only the poster can see applicants."}), 403
    rows = conn.execute("""
        SELECT a.id, a.status, a.cover_letter, a.portfolio, a.cv_name, a.created_at, a.updated_at,
               u.id AS user_id, u.name, u.university, u.course, u.year, u.skills, u.avatar
        FROM applications a JOIN users u ON u.id = a.user_id
        WHERE a.internship_id=? ORDER BY a.created_at ASC
    """, (iid,)).fetchall()
    out = []
    for a in rows:
        d = dict(a)
        d["has_cv"] = bool(d.pop("cv_name"))
        d["match"] = ai.skill_match(a["skills"] or "", r["skills"] or "")
        d["level"] = gm.level_info(gm.total_xp(conn, a["user_id"]))
        out.append(d)
    conn.close()
    return jsonify({"ok": True, "internship": {"id": r["id"], "title": r["title"], "company": r["company"]},
                    "applicants": out, "stages": APP_STAGES})


STAGE_MESSAGES = {
    "Reviewing": "Your application for “{title}” at {company} is now being reviewed.",
    "Interview": "Good news! {company} wants to interview you for “{title}”. Check your messages.",
    "Offer": "Congratulations! 🎉 You received an offer for “{title}” at {company}.",
    "Rejected": "Update on “{title}” at {company}: they won't be moving forward this time. Keep applying — the right role is out there.",
}


@app.route("/api/applications/<int:aid>/status", methods=["POST"])
def api_application_status(aid):
    user, err = require_login()
    if err: return err
    status = ((request.get_json(silent=True) or {}).get("status") or "").strip()
    if status not in APP_STAGES:
        return jsonify({"ok": False, "error": "Unknown stage."}), 400
    conn = get_db()
    a = conn.execute("""SELECT a.*, i.user_id AS poster_id, i.title, i.company FROM applications a
                        JOIN internships i ON i.id = a.internship_id WHERE a.id=?""", (aid,)).fetchone()
    if not a:
        conn.close(); return jsonify({"ok": False, "error": "Application not found."}), 404
    if a["poster_id"] != user["id"] and not is_admin(user):
        conn.close(); return jsonify({"ok": False, "error": "Only the poster can update applications."}), 403
    if a["status"] != status:
        conn.execute("UPDATE applications SET status=?, updated_at=? WHERE id=?", (status, datetime.now().isoformat(), aid))
        if status in STAGE_MESSAGES:
            notify(conn, a["user_id"], user, "application", STAGE_MESSAGES[status].format(title=a["title"], company=a["company"]),
                   "/internships?tab=applications")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": f"Moved to {status}. The applicant has been notified." if status in STAGE_MESSAGES else f"Moved to {status}."})


@app.route("/api/applications/<int:aid>/cv")
def api_application_cv(aid):
    user = current_user()
    if not user:
        abort(404)
    conn = get_db()
    a = conn.execute("""SELECT a.cv, a.cv_name, a.user_id, i.user_id AS poster_id FROM applications a
                        JOIN internships i ON i.id = a.internship_id WHERE a.id=?""", (aid,)).fetchone()
    conn.close()
    # Only the applicant, the poster and admins may open a CV — everyone else gets a 404 (no info leak)
    if not a or not a["cv"] or user["id"] not in (a["user_id"], a["poster_id"]) and not is_admin(user):
        abort(404)
    return send_from_directory(FILES_DIR, a["cv"], as_attachment=True, download_name=a["cv_name"])


# ==================================================================
# PHASE 3 — GAMIFICATION API
# ==================================================================
@app.route("/api/gamification/me")
def api_gamification_me():
    user, err = require_login()
    if err: return err
    conn = get_db()
    xp = gm.total_xp(conn, user["id"])
    data = {"ok": True, "level": gm.level_info(xp), "history": gm.xp_history(conn, user["id"], 10),
            "badges": gm.user_badges(conn, user["id"]), "rank": gm.rank_of(conn, user["id"], "all"),
            "rank_week": gm.rank_of(conn, user["id"], "week"), "rules": gm.rules_list(), "levels": gm.LEVELS}
    conn.close()
    return jsonify(data)


@app.route("/api/leaderboard")
def api_leaderboard():
    user, err = require_login()
    if err: return err
    period = request.args.get("period", "all")
    if period not in ("all", "week", "month"):
        period = "all"
    university = request.args.get("university", "").strip()
    conn = get_db()
    data = {"ok": True, "period": period, "leaders": gm.leaderboard(conn, period, university, 20),
            "campus_cup": gm.campus_cup(conn, period), "me": gm.rank_of(conn, user["id"], period)}
    conn.close()
    return jsonify(data)


# ==================================================================
# PHASE 3 — AI STUDY ASSISTANT
# ==================================================================
def assistant_context(conn, user):
    notes = [{"type": "note", "id": r["id"], "title": r["title"], "subtitle": f"{r['subject']} · by {r['author']}",
              "text": f"{r['title']} {r['title']} {r['subject']} {r['category']} {r['content']}", "text_body": r["content"],
              "link": f"/share/note/{r['id']}"}
             for r in conn.execute("SELECT n.*, u.name author FROM notes n JOIN users u ON u.id=n.user_id ORDER BY n.id DESC LIMIT 200")]
    groups = [{"type": "group", "id": r["id"], "title": r["subject"], "subtitle": f"Study group · {r['category']}",
               "text": f"{r['subject']} {r['subject']} {r['category']} {r['description']}", "link": f"/share/group/{r['id']}"}
              for r in conn.execute("SELECT * FROM groups ORDER BY id DESC LIMIT 200")]
    events = [{"type": "event", "id": r["id"], "title": r["title"], "subtitle": f"{r['date']} · {r['location']}",
               "text": f"{r['title']} {r['title']} {r['category']} {r['location']} {r['description']}", "link": f"/share/event/{r['id']}"}
              for r in conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 200")]
    internships = []
    for r in conn.execute("SELECT * FROM internships ORDER BY featured DESC, id DESC LIMIT 200"):
        v = internship_view(conn, r, None)
        internships.append({"type": "internship", "id": r["id"], "title": r["title"],
                            "subtitle": f"{r['company']} · {r['location']} · {r['mode']}",
                            "text": f"{r['title']} {r['title']} {r['company']} {r['type']} {r['skills']} {r['skills']} {r['description']}",
                            "skills": r["skills"], "is_open": v["is_open"], "days_left": v["days_left"], "mode": r["mode"],
                            "link": f"/internships?id={r['id']}"})
    return {"user": user, "level": gm.level_info(gm.total_xp(conn, user["id"])), "rules": gm.rules_list(),
            "notes": notes, "groups": groups, "events": events, "internships": internships}


def llm_complete(messages):
    """OpenAI-compatible chat completion. Only used when AI_API_KEY is set."""
    body = json.dumps({"model": AI_MODEL, "messages": messages, "temperature": 0.4, "max_tokens": 450}).encode()
    req = urllib.request.Request(AI_BASE_URL + "/chat/completions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {AI_API_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"].strip()


LLM_INTENTS = {"search", "faq", "groups", "events", "notes", "internships", "plan"}


def llm_rewrite(user, message, result, ctx, history):
    by_key = {(d["type"], d["id"]): d for key in ("notes", "groups", "events", "internships") for d in ctx[key]}
    sources = []
    for c in result["cards"]:
        d = by_key.get((c["type"], c["id"]))
        if d:
            sources.append(f"- [{d['type']}] {d['title']} ({d.get('subtitle', '')}): {d.get('text_body', d['text'])[:500]}")
    system = (
        "You are Campus Brain, the study assistant for Abuja Campus Connect, a community platform for university students "
        "in Abuja, Nigeria. Be friendly, practical and concise (under 180 words). Use only **bold** and '- ' bullet lists for formatting. "
        "When you mention platform events, study groups, notes or internships, ONLY use the items in CONTEXT — never invent any. "
        "If CONTEXT is empty, give general study or career advice. "
        f"\nStudent: {user['name']}, {user['university']}, course: {user.get('course') or 'not set'}, skills: {user.get('skills') or 'not set'}."
        "\nCONTEXT:\n" + ("\n".join(sources) if sources else "(none)") +
        "\nDRAFT ANSWER from the built-in engine (improve the wording, keep the facts):\n" + result["reply"]
    )
    msgs = [{"role": "system", "content": system}]
    for h in history[-6:]:
        msgs.append({"role": h["role"], "content": h["content"][:800]})
    msgs.append({"role": "user", "content": message})
    return llm_complete(msgs)


@app.route("/api/assistant", methods=["POST"])
def api_assistant():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    mode = data.get("mode") if data.get("mode") in ("summarize", "flashcards") else None
    note_id = data.get("note_id")
    if not message:
        return jsonify({"ok": False, "error": "Type a question first."}), 400
    if len(message) > 4000:
        return jsonify({"ok": False, "error": "That's too long — keep it under 4000 characters."}), 400
    conn = get_db()
    limit, minutes = AI_RATE_LIMIT
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat()
    recent = conn.execute("SELECT COUNT(*) c FROM ai_messages WHERE user_id=? AND role='user' AND created_at>=?",
                          (user["id"], since)).fetchone()["c"]
    if recent >= limit:
        conn.close()
        return jsonify({"ok": False, "error": f"You've asked {limit} questions in {minutes} minutes. Take a short break and try again."}), 429

    ctx = assistant_context(conn, user)
    result = ai.respond(message, ctx, mode=mode, note_id=note_id)
    engine = "Campus Brain"
    if AI_API_KEY and result["intent"] in LLM_INTENTS:
        history = [dict(r) for r in conn.execute(
            "SELECT role, content FROM ai_messages WHERE user_id=? ORDER BY id DESC LIMIT 6", (user["id"],)).fetchall()][::-1]
        try:
            result["reply"] = llm_rewrite(user, message, result, ctx, history)
            engine = f"Campus Brain + {AI_MODEL}"
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, OSError) as e:
            app.logger.warning("LLM unavailable, using built-in engine: %s", e)

    payload = {k: result[k] for k in ("cards", "flashcards", "plan", "chips")}
    payload["engine"] = engine
    now = datetime.now().isoformat()
    conn.execute("INSERT INTO ai_messages (user_id, role, content, payload, created_at) VALUES (?, 'user', ?, '{}', ?)",
                 (user["id"], message[:4000], now))
    conn.execute("INSERT INTO ai_messages (user_id, role, content, payload, created_at) VALUES (?, 'assistant', ?, ?, ?)",
                 (user["id"], result["reply"], json.dumps(payload), now))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "reply": result["reply"], "intent": result["intent"], "engine": engine, **payload})


@app.route("/api/assistant/history", methods=["GET", "DELETE"])
def api_assistant_history():
    user, err = require_login()
    if err: return err
    conn = get_db()
    if request.method == "DELETE":
        conn.execute("DELETE FROM ai_messages WHERE user_id=?", (user["id"],))
        conn.commit(); conn.close()
        return jsonify({"ok": True, "message": "Chat cleared."})
    rows = conn.execute("SELECT role, content, payload, created_at FROM ai_messages WHERE user_id=? ORDER BY id DESC LIMIT 40",
                        (user["id"],)).fetchall()[::-1]
    conn.close()
    out = []
    for r in rows:
        d = {"role": r["role"], "content": r["content"], "created_at": r["created_at"]}
        try:
            d.update(json.loads(r["payload"] or "{}"))
        except ValueError:
            pass
        out.append(d)
    return jsonify({"ok": True, "messages": out})


# ==================================================================
# PHASE 3 — REPORTS (any student can flag content)
# ==================================================================
@app.route("/api/reports", methods=["POST"])
def api_report():
    user, err = require_login()
    if err: return err
    data = request.get_json(silent=True) or {}
    item_type = (data.get("item_type") or "").strip()
    item_id = data.get("item_id")
    reason = (data.get("reason") or "").strip()
    details = (data.get("details") or "").strip()[:500]
    if reason not in REPORT_REASONS:
        return jsonify({"ok": False, "error": "Please choose a reason."}), 400
    conn = get_db()
    row = content_row(conn, item_type, item_id)
    if not row:
        conn.close(); return jsonify({"ok": False, "error": "That post no longer exists."}), 404
    if row["user_id"] == user["id"]:
        conn.close(); return jsonify({"ok": False, "error": "You can't report your own post."}), 400
    dup = conn.execute("SELECT 1 FROM reports WHERE reporter_id=? AND item_type=? AND item_id=? AND status='open'",
                       (user["id"], item_type, item_id)).fetchone()
    if dup:
        conn.close(); return jsonify({"ok": True, "message": "You've already reported this. A moderator will review it."})
    conn.execute("INSERT INTO reports (reporter_id, item_type, item_id, reason, details, status, created_at) VALUES (?, ?, ?, ?, ?, 'open', ?)",
                 (user["id"], item_type, item_id, reason, details, datetime.now().isoformat()))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": "Thanks for reporting. A moderator will review it."})


# ==================================================================
# PHASE 3 — ADMIN DASHBOARD API
# ==================================================================
@app.route("/api/admin/overview")
def api_admin_overview():
    _admin, err = require_admin()
    if err: return err
    conn = get_db()
    c = lambda sql, args=(): conn.execute(sql, args).fetchone()[0]
    today = date.today()
    days = [(today - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    start = days[0]
    signups = {r[0]: r[1] for r in conn.execute(
        "SELECT substr(created_at,1,10) d, COUNT(*) FROM users WHERE created_at>=? GROUP BY d", (start,))}
    activity = Counter()
    for table in ("events", "groups", "notes", "internships", "comments", "applications"):
        for r in conn.execute(f"SELECT substr(created_at,1,10) d, COUNT(*) FROM {table} WHERE created_at>=? GROUP BY d", (start,)):
            activity[r[0]] += r[1]
    week_ago = (datetime.now() - timedelta(days=7)).isoformat()
    open_internships = sum(1 for r in conn.execute("SELECT * FROM internships") if internship_view(conn, r, None)["is_open"])
    data = {
        "ok": True,
        "kpis": {
            "users": c("SELECT COUNT(*) FROM users"),
            "new_users_7d": c("SELECT COUNT(*) FROM users WHERE created_at>=?", (week_ago,)),
            "banned": c("SELECT COUNT(*) FROM users WHERE is_banned=1"),
            "posts": c("SELECT (SELECT COUNT(*) FROM events)+(SELECT COUNT(*) FROM groups)+(SELECT COUNT(*) FROM notes)"),
            "open_internships": open_internships,
            "applications": c("SELECT COUNT(*) FROM applications"),
            "comments": c("SELECT COUNT(*) FROM comments"),
            "messages": c("SELECT COUNT(*) FROM messages"),
            "ai_questions": c("SELECT COUNT(*) FROM ai_messages WHERE role='user'"),
            "open_reports": c("SELECT COUNT(*) FROM reports WHERE status='open'"),
            "xp_awarded": c("SELECT COALESCE(SUM(points),0) FROM xp_events"),
            "tickets_sold": c("SELECT COUNT(*) FROM tickets WHERE status='paid'"),
            "revenue_naira": c("SELECT COALESCE(SUM(amount),0) FROM tickets WHERE status='paid'") // 100,
        },
        "signups": [{"date": d, "count": signups.get(d, 0)} for d in days],
        "activity": [{"date": d, "count": activity.get(d, 0)} for d in days],
        "content_mix": [
            {"label": "Events", "count": c("SELECT COUNT(*) FROM events")},
            {"label": "Study groups", "count": c("SELECT COUNT(*) FROM groups")},
            {"label": "Notes", "count": c("SELECT COUNT(*) FROM notes")},
            {"label": "Internships", "count": c("SELECT COUNT(*) FROM internships")},
            {"label": "Comments", "count": c("SELECT COUNT(*) FROM comments")},
        ],
        "by_university": [{"label": r[0], "count": r[1]} for r in conn.execute(
            "SELECT university, COUNT(*) n FROM users GROUP BY university ORDER BY n DESC")],
        "pipeline": [{"label": s, "count": c("SELECT COUNT(*) FROM applications WHERE status=?", (s,))} for s in APP_STAGES],
        "top_contributors": gm.leaderboard(conn, "all", "", 5),
    }
    conn.close()
    return jsonify(data)


@app.route("/api/admin/users")
def api_admin_users():
    _admin, err = require_admin()
    if err: return err
    q = request.args.get("q", "").strip().lower()
    conn = get_db()
    rows = conn.execute("""
        SELECT u.id, u.name, u.email, u.university, u.role, u.is_banned, u.created_at, u.avatar,
               (SELECT COALESCE(SUM(points),0) FROM xp_events x WHERE x.user_id=u.id) AS xp,
               (SELECT COUNT(*) FROM events WHERE user_id=u.id) + (SELECT COUNT(*) FROM groups WHERE user_id=u.id)
                 + (SELECT COUNT(*) FROM notes WHERE user_id=u.id) AS posts,
               (SELECT COUNT(*) FROM reports r WHERE r.status='open' AND (
                   (r.item_type='event' AND r.item_id IN (SELECT id FROM events WHERE user_id=u.id)) OR
                   (r.item_type='note' AND r.item_id IN (SELECT id FROM notes WHERE user_id=u.id)) OR
                   (r.item_type='group' AND r.item_id IN (SELECT id FROM groups WHERE user_id=u.id)) OR
                   (r.item_type='comment' AND r.item_id IN (SELECT id FROM comments WHERE user_id=u.id)) OR
                   (r.item_type='internship' AND r.item_id IN (SELECT id FROM internships WHERE user_id=u.id)))) AS reports
        FROM users u ORDER BY u.id DESC
    """).fetchall()
    conn.close()
    users = [dict(r) for r in rows if not q or q in f"{r['name']} {r['email']} {r['university']}".lower()]
    for u in users:
        u["level"] = gm.level_info(u["xp"])
    return jsonify({"ok": True, "users": users})


@app.route("/api/admin/users/<int:uid>", methods=["POST"])
def api_admin_user_action(uid):
    admin, err = require_admin()
    if err: return err
    action = ((request.get_json(silent=True) or {}).get("action") or "").strip()
    if uid == admin["id"]:
        return jsonify({"ok": False, "error": "You can't change your own account here."}), 400
    actions = {"ban": ("is_banned", 1, "suspended"), "unban": ("is_banned", 0, "restored"),
               "make_admin": ("role", "admin", "promoted to admin"), "remove_admin": ("role", "student", "set back to student")}
    if action not in actions:
        return jsonify({"ok": False, "error": "Unknown action."}), 400
    conn = get_db()
    target = conn.execute("SELECT id, name FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        conn.close(); return jsonify({"ok": False, "error": "User not found."}), 404
    col, val, word = actions[action]
    conn.execute(f"UPDATE users SET {col}=? WHERE id=?", (val, uid))
    log_admin(conn, admin, action.replace("_", " ").title(), f"User #{uid} {target['name']}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": f"{target['name']} was {word}."})


@app.route("/api/admin/content")
def api_admin_content():
    _admin, err = require_admin()
    if err: return err
    kind = request.args.get("type", "all")
    q = request.args.get("q", "").strip().lower()
    conn = get_db()
    sources = {
        "event": "SELECT 'event' t, e.id, e.title title, e.created_at, u.name author, u.id author_id FROM events e JOIN users u ON u.id=e.user_id",
        "group": "SELECT 'group' t, g.id, g.subject title, g.created_at, u.name author, u.id author_id FROM groups g JOIN users u ON u.id=g.user_id",
        "note": "SELECT 'note' t, n.id, n.title title, n.created_at, u.name author, u.id author_id FROM notes n JOIN users u ON u.id=n.user_id",
        "internship": "SELECT 'internship' t, i.id, i.title || ' · ' || i.company title, i.created_at, u.name author, u.id author_id FROM internships i JOIN users u ON u.id=i.user_id",
        "comment": "SELECT 'comment' t, c.id, c.content title, c.created_at, u.name author, u.id author_id FROM comments c JOIN users u ON u.id=c.user_id",
    }
    chosen = sources.values() if kind == "all" else [sources[kind]] if kind in sources else []
    rows = []
    for sql in chosen:
        rows += [dict(r) for r in conn.execute(sql)]
    rows.sort(key=lambda r: r["created_at"], reverse=True)
    if q:
        rows = [r for r in rows if q in f"{r['title']} {r['author']}".lower()]
    rows = rows[:80]
    for r in rows:
        r["reports"] = conn.execute("SELECT COUNT(*) FROM reports WHERE item_type=? AND item_id=? AND status='open'",
                                    (r["t"], r["id"])).fetchone()[0]
        r["link"] = f"/internships?id={r['id']}" if r["t"] == "internship" else (None if r["t"] == "comment" else f"/share/{r['t']}/{r['id']}")
        if r["t"] == "internship":
            r["featured"] = conn.execute("SELECT featured FROM internships WHERE id=?", (r["id"],)).fetchone()[0]
    conn.close()
    return jsonify({"ok": True, "items": rows})


@app.route("/api/admin/content/<item_type>/<int:item_id>", methods=["DELETE"])
def api_admin_delete(item_type, item_id):
    _admin, err = require_admin()
    if err: return err
    if item_type not in list(CONTENT_TABLES) + ["comment"]:
        return jsonify({"ok": False, "error": "Unknown content type."}), 400
    return delete_endpoint(item_type, item_id)


@app.route("/api/admin/internships/<int:iid>/feature", methods=["POST"])
def api_admin_feature(iid):
    admin, err = require_admin()
    if err: return err
    conn = get_db()
    r = conn.execute("SELECT featured, title FROM internships WHERE id=?", (iid,)).fetchone()
    if not r:
        conn.close(); return jsonify({"ok": False, "error": "Internship not found."}), 404
    new = 0 if r["featured"] else 1
    conn.execute("UPDATE internships SET featured=? WHERE id=?", (new, iid))
    log_admin(conn, admin, "Featured internship" if new else "Unfeatured internship", f"#{iid} {r['title']}")
    conn.commit(); conn.close()
    return jsonify({"ok": True, "featured": bool(new), "message": "Internship featured at the top of the board." if new else "Internship unfeatured."})


@app.route("/api/admin/reports")
def api_admin_reports():
    _admin, err = require_admin()
    if err: return err
    status = request.args.get("status", "open")
    conn = get_db()
    rows = conn.execute("""SELECT r.*, u.name reporter FROM reports r JOIN users u ON u.id=r.reporter_id
                           WHERE r.status=? ORDER BY r.id DESC LIMIT 100""", (status,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        row = content_row(conn, r["item_type"], r["item_id"])
        d["title"] = content_title(row, r["item_type"])
        d["exists"] = bool(row)
        if row:
            author = conn.execute("SELECT id, name FROM users WHERE id=?", (row["user_id"],)).fetchone()
            d["author"], d["author_id"] = (author["name"], author["id"]) if author else ("Unknown", None)
        out.append(d)
    conn.close()
    return jsonify({"ok": True, "reports": out})


@app.route("/api/admin/reports/<int:rid>", methods=["POST"])
def api_admin_report_action(rid):
    admin, err = require_admin()
    if err: return err
    action = ((request.get_json(silent=True) or {}).get("action") or "").strip()
    conn = get_db()
    r = conn.execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not r:
        conn.close(); return jsonify({"ok": False, "error": "Report not found."}), 404
    if action == "dismiss":
        conn.execute("UPDATE reports SET status='dismissed' WHERE id=?", (rid,))
        log_admin(conn, admin, "Dismissed report", f"#{rid} on {r['item_type']} #{r['item_id']}")
        conn.commit(); conn.close()
        return jsonify({"ok": True, "message": "Report dismissed."})
    if action == "remove":
        conn.close()
        resp = delete_endpoint(r["item_type"], r["item_id"])
        conn = get_db()
        conn.execute("UPDATE reports SET status='resolved' WHERE item_type=? AND item_id=? AND status='open'", (r["item_type"], r["item_id"]))
        conn.commit(); conn.close()
        return resp
    conn.close()
    return jsonify({"ok": False, "error": "Unknown action."}), 400


@app.route("/api/admin/log")
def api_admin_log():
    _admin, err = require_admin()
    if err: return err
    conn = get_db()
    rows = conn.execute("""SELECT l.*, u.name admin FROM admin_log l JOIN users u ON u.id=l.admin_id
                           ORDER BY l.id DESC LIMIT 40""").fetchall()
    conn.close()
    return jsonify({"ok": True, "log": [dict(r) for r in rows]})


# ==================================================================
# PHASE 3 — SCHEMA, SEED DATA & XP BACKFILL
# ==================================================================
def migrate_phase3():
    conn = get_db()
    add_column(conn, "users", "role", "TEXT DEFAULT 'student'")
    add_column(conn, "users", "is_banned", "INTEGER DEFAULT 0")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS xp_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, action TEXT NOT NULL,
            ref_key TEXT NOT NULL, points INTEGER NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(user_id, action, ref_key));
        CREATE INDEX IF NOT EXISTS idx_xp_user ON xp_events(user_id, created_at);
        CREATE TABLE IF NOT EXISTS internships (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, company TEXT NOT NULL, title TEXT NOT NULL,
            location TEXT NOT NULL, mode TEXT NOT NULL, type TEXT NOT NULL, stipend TEXT DEFAULT '', deadline TEXT NOT NULL,
            description TEXT NOT NULL, requirements TEXT DEFAULT '', skills TEXT DEFAULT '', status TEXT DEFAULT 'open',
            featured INTEGER DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT, internship_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
            cover_letter TEXT NOT NULL, portfolio TEXT DEFAULT '', cv TEXT DEFAULT '', cv_name TEXT DEFAULT '',
            status TEXT DEFAULT 'Applied', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            UNIQUE(internship_id, user_id));
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reporter_id INTEGER NOT NULL, item_type TEXT NOT NULL,
            item_id INTEGER NOT NULL, reason TEXT NOT NULL, details TEXT DEFAULT '', status TEXT DEFAULT 'open',
            created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS admin_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT, admin_id INTEGER NOT NULL, action TEXT NOT NULL,
            target TEXT DEFAULT '', created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS ai_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL, payload TEXT DEFAULT '{}', created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_ai_user ON ai_messages(user_id, created_at);
    """)
    now = datetime.now().isoformat()

    # Admin account (change ADMIN_PASSWORD in production!)
    if not conn.execute("SELECT 1 FROM users WHERE role='admin'").fetchone():
        if not conn.execute("SELECT 1 FROM users WHERE email='admin@abujacampusconnect.ng'").fetchone():
            conn.execute("""INSERT INTO users (name, email, university, password_hash, bio, role, created_at)
                            VALUES ('Platform Admin', 'admin@abujacampusconnect.ng', 'University of Abuja', ?, 
                            'Moderation account for Abuja Campus Connect.', 'admin', ?)""",
                         (generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin1234")), now))
        else:
            conn.execute("UPDATE users SET role='admin' WHERE email='admin@abujacampusconnect.ng'")
    for email in [e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()]:
        conn.execute("UPDATE users SET role='admin' WHERE email=?", (email,))

    # Demo internships — the companies are FICTIONAL, named after Abuja districts
    team = conn.execute("SELECT id FROM users WHERE email='team@abujacampusconnect.ng'").fetchone()
    if team and conn.execute("SELECT COUNT(*) FROM internships").fetchone()[0] == 0:
        d = lambda n: (date.today() + timedelta(days=n)).isoformat()
        demo = [
            ("Wuse Fintech Labs", "Backend Engineering Intern", "Wuse II, Abuja", "Hybrid", "Internship", "₦80,000 / month", d(21),
             "Join our payments team and help build the APIs that power mobile transfers for small businesses across the FCT. "
             "You'll pair with a senior engineer, ship real features and present a demo at the end of the programme.",
             "Currently in 300 level or above (or recent graduate)\nComfortable writing Python\nUnderstands REST APIs and databases\nCan commit 3 days a week for 6 months",
             "Python, Flask, SQL, Git", 1),
            ("Jabi Lake Analytics", "Data Analyst (SIWES placement)", "Jabi, Abuja", "On-site", "SIWES", "₦50,000 / month", d(14),
             "Six-month SIWES placement for students in Statistics, Computer Science, Economics or Mathematics. You'll clean "
             "datasets, build dashboards for retail clients, and learn how analytics drives business decisions.",
             "Eligible for SIWES this session\nGood with spreadsheets\nCurious about data and patterns\nITF logbook will be signed weekly",
             "Excel, SQL, Python, Power BI", 0),
            ("Maitama Creative Studio", "UI/UX Design Intern", "Maitama, Abuja", "Remote", "Part-time", "₦60,000 / month", d(10),
             "Design web and mobile screens for NGO and startup clients. You'll run user interviews, sketch wireframes, and "
             "turn feedback into polished Figma prototypes.",
             "A portfolio with at least 2 design projects (class projects count)\nBasic Figma skills\nGood written English",
             "Figma, User research, Prototyping", 0),
            ("Garki Health Systems", "IT Support Intern", "Garki Area 11, Abuja", "On-site", "SIWES", "₦40,000 / month", d(30),
             "Support doctors and nurses using our clinic management software. Set up computers and networks, troubleshoot "
             "issues and document fixes. A great first step into IT operations.",
             "Studying Computer Science, IT or Electrical Engineering\nFriendly and patient with non-technical users\nAvailable Monday to Friday",
             "Networking, Windows, Customer service", 0),
            ("Gwarinpa Solar Co.", "Graduate Trainee — Solar Energy", "Gwarinpa, Abuja", "On-site", "Graduate trainee", "₦150,000 / month", d(45),
             "A 12-month graduate programme designing and installing solar systems for homes and schools in the FCT. Rotate "
             "through design, installation and customer success teams.",
             "BEng/BSc in Electrical, Mechanical or Renewable Energy Engineering\nNYSC completed or exempted\nWilling to travel within the FCT",
             "Electrical engineering, AutoCAD, Excel", 0),
        ]
        for (company, title, loc, mode, typ, stipend, deadline, desc, reqs, skills, featured) in demo:
            conn.execute("""INSERT INTO internships (user_id, company, title, location, mode, type, stipend, deadline, description,
                            requirements, skills, status, featured, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)""",
                         (team["id"], company, title, loc, mode, typ, stipend, deadline, desc, reqs, skills, featured, now))

    # XP backfill for content created before Phase 3 (idempotent thanks to the UNIQUE ledger key)
    ins = "INSERT OR IGNORE INTO xp_events (user_id, action, ref_key, points, created_at) VALUES (?, ?, ?, ?, ?)"
    P = {k: v[0] for k, v in gm.XP_RULES.items()}
    for t, action in (("event", "post_event"), ("group", "post_group"), ("note", "post_note"), ("internship", "post_internship")):
        for r in conn.execute(f"SELECT id, user_id, created_at FROM {CONTENT_TABLES[t][0]}").fetchall():
            conn.execute(ins, (r["user_id"], action, f"{t}:{r['id']}", P[action], r["created_at"]))
    for r in conn.execute("SELECT id, user_id, item_type, item_id, created_at FROM comments").fetchall():
        conn.execute(ins, (r["user_id"], "comment", f"{r['item_type']}:{r['item_id']}:comment:{r['id']}", P["comment"], r["created_at"]))
    for r in conn.execute("""SELECT r.event_id, r.user_id, r.created_at FROM event_rsvps r JOIN events e ON e.id=r.event_id
                             WHERE e.user_id != r.user_id""").fetchall():
        conn.execute(ins, (r["user_id"], "rsvp", f"event:{r['event_id']}:rsvp", P["rsvp"], r["created_at"]))
    for r in conn.execute("""SELECT m.group_id, m.user_id, m.created_at FROM group_members m JOIN groups g ON g.id=m.group_id
                             WHERE g.user_id != m.user_id""").fetchall():
        conn.execute(ins, (r["user_id"], "join_group", f"group:{r['group_id']}:join", P["join_group"], r["created_at"]))
    for t, table in (("event", "events"), ("group", "groups"), ("note", "notes")):
        for r in conn.execute(f"""SELECT l.item_id, l.user_id liker, l.created_at, x.user_id author FROM likes l
                                  JOIN {table} x ON x.id=l.item_id WHERE l.item_type=? AND l.user_id != x.user_id""", (t,)).fetchall():
            conn.execute(ins, (r["author"], "like_received", f"{t}:{r['item_id']}:like:{r['liker']}", P["like_received"], r["created_at"]))
    for r in conn.execute("SELECT id, bio, course, skills, avatar, created_at FROM users").fetchall():
        if r["bio"] and r["course"] and r["skills"]:
            conn.execute(ins, (r["id"], "profile_complete", "profile", P["profile_complete"], r["created_at"]))
        if r["avatar"]:
            conn.execute(ins, (r["id"], "avatar", "avatar", P["avatar"], r["created_at"]))
    conn.commit()
    conn.close()


migrate_phase3()


def json_blob(d):
    return " ".join([str(v) for v in d.values() if v is not None])

@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "Abuja Campus Connect", "phase": 4, "time": datetime.now().isoformat()})


# ==================================================================
# PHASE 4 — LAUNCH & SCALE
#   4.1 production hardening (login rate limit, uploads on persistent disk)
#   4.2 Paystack payments → event tickets with QR check-in
#   4.3 PWA (manifest, service worker, offline page)
#   4.5 SEO (robots, sitemap, structured data) + privacy-friendly analytics
# ==================================================================
PAYSTACK_SECRET_KEY = os.environ.get("PAYSTACK_SECRET_KEY", "").strip()
PAYSTACK_PUBLIC_KEY = os.environ.get("PAYSTACK_PUBLIC_KEY", "").strip()
PAYSTACK_API = "https://api.paystack.co"
PENDING_HOLD_MINUTES = 30          # an unpaid checkout holds a seat this long
MAX_TICKET_PRICE = 1_000_000       # ₦
LOGIN_MAX_FAILS, LOGIN_WINDOW_MIN = 8, 15
SITE_NAME = "Abuja Campus Connect"
BOT_HINTS = ("bot", "crawl", "spider", "slurp", "facebookexternalhit", "whatsapp", "preview", "headless", "curl", "python-requests")


def migrate_phase4():
    conn = get_db()
    c = conn.cursor()
    add_column(c, "events", "price", "INTEGER DEFAULT 0")       # whole naira; 0 = free (RSVP)
    add_column(c, "events", "capacity", "INTEGER DEFAULT 0")    # 0 = unlimited
    c.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        reference TEXT NOT NULL UNIQUE,
        code TEXT NOT NULL UNIQUE,
        amount INTEGER NOT NULL,             -- kobo (Paystack's unit)
        status TEXT NOT NULL DEFAULT 'pending',   -- pending | paid | failed
        provider TEXT NOT NULL DEFAULT 'demo',    -- paystack | demo
        created_at TEXT NOT NULL,
        paid_at TEXT,
        checked_in_at TEXT
    )""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tickets_event ON tickets(event_id, status)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id)")
    c.execute("""CREATE TABLE IF NOT EXISTS login_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ip TEXT, email TEXT, created_at TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_login_attempts ON login_attempts(created_at)")
    c.execute("""CREATE TABLE IF NOT EXISTS page_views (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        day TEXT NOT NULL, path TEXT NOT NULL, visitor TEXT NOT NULL,
        referrer TEXT, device TEXT, created_at TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_page_views_day ON page_views(day)")
    # Demo: make the career fair a ticketed event so payments can be tried immediately
    fair = c.execute("SELECT id, price FROM events WHERE title LIKE 'Abuja Tech Career Fair%' ORDER BY id LIMIT 1").fetchone()
    if fair and not fair["price"] and not c.execute("SELECT 1 FROM tickets LIMIT 1").fetchone():
        c.execute("UPDATE events SET price=2000, capacity=150 WHERE id=?", (fair["id"],))
    conn.commit()
    conn.close()


# ---------------- 4.1 production helpers ----------------
if os.environ.get("DATA_DIR"):
    @app.route("/static/uploads/<path:filename>")
    def persistent_uploads(filename):
        """Uploads live on the persistent disk in production but keep their /static/uploads/ URLs."""
        return send_from_directory(UPLOAD_DIR, filename, max_age=60 * 60 * 24 * 7)


def client_ip():
    return (request.remote_addr or "0.0.0.0")[:64]


def login_blocked(email):
    """Max LOGIN_MAX_FAILS failed sign-ins per IP *or* per email every LOGIN_WINDOW_MIN minutes."""
    since = (datetime.now() - timedelta(minutes=LOGIN_WINDOW_MIN)).isoformat()
    conn = get_db()
    by_ip = conn.execute("SELECT COUNT(*) FROM login_attempts WHERE ip=? AND created_at>=?", (client_ip(), since)).fetchone()[0]
    by_email = conn.execute("SELECT COUNT(*) FROM login_attempts WHERE email=? AND created_at>=?", (email, since)).fetchone()[0]
    conn.close()
    return by_ip >= LOGIN_MAX_FAILS or by_email >= LOGIN_MAX_FAILS


def record_login_failure(email):
    conn = get_db()
    conn.execute("INSERT INTO login_attempts (ip, email, created_at) VALUES (?, ?, ?)", (client_ip(), email, datetime.now().isoformat()))
    conn.execute("DELETE FROM login_attempts WHERE created_at < ?", ((datetime.now() - timedelta(days=1)).isoformat(),))
    conn.commit(); conn.close()


def clear_login_failures(email):
    conn = get_db()
    # Only forget failures for *this* account. Clearing by IP would let an attacker sign into their own
    # account to reset the counter while brute-forcing someone else's.
    conn.execute("DELETE FROM login_attempts WHERE email=?", (email,))
    conn.commit(); conn.close()


# ---------------- 4.2 payments & tickets ----------------
def naira(kobo):
    return f"₦{kobo // 100:,}"


def payments_mode():
    return "paystack" if PAYSTACK_SECRET_KEY else "demo"


def paystack_request(method, path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(PAYSTACK_API + path, data=body, method=method, headers={
        "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def tickets_taken(conn, event_id, exclude_user=None):
    hold = (datetime.now() - timedelta(minutes=PENDING_HOLD_MINUTES)).isoformat()
    sql = "SELECT COUNT(*) FROM tickets WHERE event_id=? AND (status='paid' OR (status='pending' AND created_at>=?))"
    args = [event_id, hold]
    if exclude_user:
        sql += " AND user_id != ?"; args.append(exclude_user)
    return conn.execute(sql, args).fetchone()[0]


def event_ticket_info(conn, ev, me):
    """Extra fields for ticketed events, merged into the events API."""
    price = ev["price"] or 0
    sold = conn.execute("SELECT COUNT(*) FROM tickets WHERE event_id=? AND status='paid'", (ev["id"],)).fetchone()[0] if price else 0
    mine = None
    if me and price:
        t = conn.execute("SELECT code FROM tickets WHERE event_id=? AND user_id=? AND status='paid' ORDER BY id DESC LIMIT 1",
                         (ev["id"], me["id"])).fetchone()
        mine = t["code"] if t else None
    cap = ev["capacity"] or 0
    return {"price": price, "capacity": cap, "tickets_sold": sold, "my_ticket": mine,
            "sold_out": bool(price and cap and tickets_taken(conn, ev["id"], me["id"] if me else None) >= cap and not mine)}


def mark_ticket_paid(conn, t, provider_ref=None):
    """Idempotent: confirm a payment, add the buyer as an attendee, award XP, tell the organiser."""
    if t["status"] == "paid":
        return False
    cur = conn.execute("UPDATE tickets SET status='paid', paid_at=? WHERE id=? AND status!='paid'", (datetime.now().isoformat(), t["id"]))
    if not cur.rowcount:      # webhook and callback raced: the other one already fulfilled it
        return False
    conn.execute("INSERT OR IGNORE INTO event_rsvps (event_id, user_id, created_at) VALUES (?, ?, ?)",
                 (t["event_id"], t["user_id"], datetime.now().isoformat()))
    ev = conn.execute("SELECT id, title, user_id FROM events WHERE id=?", (t["event_id"],)).fetchone()
    buyer = conn.execute("SELECT id, name FROM users WHERE id=?", (t["user_id"],)).fetchone()
    if ev and buyer:
        if ev["user_id"] != buyer["id"]:
            gm.award(conn, buyer["id"], "rsvp", f"event:{ev['id']}:rsvp")
        notify(conn, ev["user_id"], dict(buyer), "ticket",
               f"{buyer['name']} bought a ticket ({naira(t['amount'])}) for “{ev['title']}”.", "/tickets")
    return True


def ticket_by(conn, field, value):
    return conn.execute(f"""SELECT t.*, e.title AS event_title, e.date AS event_date, e.location AS event_location,
                                   e.user_id AS organiser_id, e.cover AS event_cover, u.name AS holder_name, u.email AS holder_email,
                                   u.university AS holder_university
                            FROM tickets t JOIN events e ON e.id=t.event_id JOIN users u ON u.id=t.user_id
                            WHERE t.{field}=?""", (value,)).fetchone()


@app.route("/api/events/<int:event_id>/checkout", methods=["POST"])
def api_checkout(event_id):
    user, err = require_login()
    if err: return err
    conn = get_db()
    # Make capacity checking and reserving the seat one write transaction.
    conn.execute("BEGIN IMMEDIATE")
    ev = conn.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
    if not ev:
        conn.close(); return jsonify({"ok": False, "error": "Event not found."}), 404
    if not ev["price"]:
        conn.close(); return jsonify({"ok": False, "error": "This event is free — just RSVP."}), 400
    if ev["user_id"] == user["id"]:
        conn.close(); return jsonify({"ok": False, "error": "You're the organiser — you don't need a ticket."}), 400
    paid = conn.execute("SELECT code FROM tickets WHERE event_id=? AND user_id=? AND status='paid'", (event_id, user["id"])).fetchone()
    if paid:
        conn.close(); return jsonify({"ok": True, "already": True, "url": f"/tickets/{paid['code']}", "message": "You already have a ticket."})
    if ev["capacity"] and tickets_taken(conn, event_id, user["id"]) >= ev["capacity"]:
        conn.close(); return jsonify({"ok": False, "error": "Sorry, this event is sold out."}), 409
    # One open checkout per person per event: drop older pending ones
    conn.execute("DELETE FROM tickets WHERE event_id=? AND user_id=? AND status='pending'", (event_id, user["id"]))
    reference = "ACC-" + secrets.token_hex(6).upper()
    code = secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")
    amount = int(ev["price"]) * 100
    conn.execute("""INSERT INTO tickets (event_id, user_id, reference, code, amount, status, provider, created_at)
                    VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)""",
                 (event_id, user["id"], reference, code, amount, payments_mode(), datetime.now().isoformat()))
    conn.commit()
    if payments_mode() == "demo":
        conn.close()
        return jsonify({"ok": True, "mode": "demo", "url": f"/pay/demo/{reference}"})
    try:
        res = paystack_request("POST", "/transaction/initialize", {
            "email": user["email"], "amount": amount, "currency": "NGN", "reference": reference,
            "callback_url": url_for("payment_callback", _external=True),
            "metadata": {"event_id": event_id, "user_id": user["id"], "event": ev["title"],
                         "custom_fields": [{"display_name": "Event", "variable_name": "event", "value": ev["title"]}]},
        })
        details = res.get("data") if isinstance(res, dict) else None
        checkout_url = details.get("authorization_url") if isinstance(details, dict) else None
        if not res or not isinstance(res, dict) or not res.get("status") or not isinstance(checkout_url, str):
            raise ValueError("Invalid checkout response")
        target = urllib.parse.urlsplit(checkout_url)
        if target.scheme != "https" or not target.hostname:
            raise ValueError("Invalid checkout URL")
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError) as e:
        conn.execute("UPDATE tickets SET status='failed' WHERE reference=?", (reference,))
        conn.commit(); conn.close()
        app.logger.warning("Paystack initialize failed: %s", e)
        return jsonify({"ok": False, "error": "Couldn't start the payment. Please try again in a moment."}), 502
    conn.close()
    return jsonify({"ok": True, "mode": "paystack", "url": checkout_url})


@app.route("/pay/demo/<reference>")
def demo_checkout(reference):
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    conn = get_db()
    t = ticket_by(conn, "reference", reference)
    conn.close()
    if not t or t["user_id"] != user["id"]:
        abort(404)
    if t["status"] == "paid":
        return redirect(f"/tickets/{t['code']}")
    if payments_mode() != "demo":
        abort(404)
    return render_template("checkout.html", user=user, t=t, amount=naira(t["amount"]))


@app.route("/api/payments/demo/<reference>", methods=["POST"])
def demo_pay(reference):
    """Test-mode only: simulates a successful card payment. Disabled automatically once Paystack keys are set."""
    user, err = require_login()
    if err: return err
    if payments_mode() != "demo":
        return jsonify({"ok": False, "error": "Test payments are disabled."}), 403
    action = (request.get_json(silent=True) or {}).get("action", "pay")
    conn = get_db()
    t = conn.execute("SELECT * FROM tickets WHERE reference=?", (reference,)).fetchone()
    if not t or t["user_id"] != user["id"]:
        conn.close(); return jsonify({"ok": False, "error": "Payment not found."}), 404
    if action == "cancel":
        conn.execute("UPDATE tickets SET status='failed' WHERE id=? AND status='pending'", (t["id"],))
        conn.commit(); conn.close()
        return jsonify({"ok": True, "url": "/dashboard", "message": "Payment cancelled."})
    if t["status"] == "failed":
        conn.close(); return jsonify({"ok": False, "error": "This checkout expired. Start again from the event."}), 400
    mark_ticket_paid(conn, t)
    conn.commit(); conn.close()
    return jsonify({"ok": True, "url": f"/tickets/{t['code']}?paid=1", "message": "Payment successful. Here's your ticket!", "xp": 2})


def payment_matches(data, ticket):
    return type(data.get("amount")) is int and data["amount"] == ticket["amount"] and data.get("currency") == "NGN"


def verify_and_fulfil(conn, reference):
    """Ask Paystack directly (never trust the browser) and fulfil if amount + currency match."""
    t = conn.execute("SELECT * FROM tickets WHERE reference=?", (reference,)).fetchone()
    if not t:
        return None, "unknown"
    if t["status"] == "paid":
        return t, "paid"
    res = paystack_request("GET", f"/transaction/verify/{urllib.parse.quote(reference)}")
    data = res.get("data")
    if not isinstance(data, dict):
        return t, "pending"
    if res.get("status") and data.get("status") == "success" and payment_matches(data, t):
        mark_ticket_paid(conn, t)
        conn.commit()
        return t, "paid"
    if data.get("status") in ("failed", "abandoned", "reversed"):
        conn.execute("UPDATE tickets SET status='failed' WHERE id=? AND status='pending'", (t["id"],))
        conn.commit()
    return t, data.get("status", "pending")


@app.route("/payments/callback")
def payment_callback():
    """Paystack redirects the buyer here after checkout."""
    reference = request.args.get("reference") or request.args.get("trxref") or ""
    if not reference or payments_mode() != "paystack":
        return redirect("/tickets")
    conn = get_db()
    try:
        t, status = verify_and_fulfil(conn, reference)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        app.logger.warning("Paystack verify failed: %s", e)
        t, status = None, "error"
    conn.close()
    if t and status == "paid":
        return redirect(f"/tickets/{t['code']}?paid=1")
    return redirect("/tickets?payment=" + ("pending" if status in ("pending", "ongoing", "error") else "failed"))


@app.route("/api/payments/webhook", methods=["POST"])
def paystack_webhook():
    """Server-to-server confirmation. Signature = HMAC-SHA512(secret key, raw body)."""
    if not PAYSTACK_SECRET_KEY:
        return jsonify({"ok": False}), 404
    raw = request.get_data()
    expected = hmac.new(PAYSTACK_SECRET_KEY.encode(), raw, hashlib.sha512).hexdigest()
    if not hmac.compare_digest(expected, request.headers.get("X-Paystack-Signature", "")):
        return jsonify({"ok": False, "error": "bad signature"}), 401
    try:
        evt = json.loads(raw.decode() or "{}")
    except ValueError:
        return jsonify({"ok": False}), 400
    if not isinstance(evt, dict):
        return jsonify({"ok": False}), 400
    if evt.get("event") == "charge.success":
        data = evt.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("reference"), str):
            return jsonify({"ok": False}), 400
        conn = get_db()
        t = conn.execute("SELECT * FROM tickets WHERE reference=?", (data.get("reference", ""),)).fetchone()
        if t and payment_matches(data, t):
            mark_ticket_paid(conn, t)
            conn.commit()
        conn.close()
    return jsonify({"ok": True})   # always 200 so Paystack stops retrying


def ticket_access(user, t):
    if not user or not t:
        return None
    if t["user_id"] == user["id"]:
        return "holder"
    if t["organiser_id"] == user["id"] or is_admin(user):
        return "organiser"
    return None


@app.route("/tickets")
def tickets_page():
    user = current_user()
    if not user:
        return redirect(url_for("login_page"))
    return render_template("tickets.html", user=user, active="tickets", mode=payments_mode(),
                           payment_status=request.args.get("payment", ""))


@app.route("/tickets/<code>")
def ticket_page(code):
    user = current_user()
    if not user:
        return redirect(url_for("login_page") + "?next=/tickets/" + code)
    conn = get_db()
    t = ticket_by(conn, "code", code)
    conn.close()
    role = ticket_access(user, t)
    if not role or t["status"] != "paid":
        abort(404)
    return render_template("ticket.html", user=user, t=t, role=role, amount=naira(t["amount"]),
                           just_paid=request.args.get("paid") == "1", active="tickets")


@app.route("/tickets/<code>/qr.svg")
def ticket_qr(code):
    user = current_user()
    conn = get_db()
    t = ticket_by(conn, "code", code)
    conn.close()
    if not ticket_access(user, t):
        abort(404)
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(url_for("ticket_page", code=code, _external=True),
                      image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return Response(buf.getvalue(), mimetype="image/svg+xml", headers={"Cache-Control": "private, max-age=3600"})


@app.route("/api/tickets/<code>/checkin", methods=["POST"])
def api_checkin(code):
    user, err = require_login()
    if err: return err
    conn = get_db()
    t = ticket_by(conn, "code", code)
    if ticket_access(user, t) != "organiser" or t["status"] != "paid":
        conn.close(); return jsonify({"ok": False, "error": "Only the organiser can check tickets in."}), 403
    if t["checked_in_at"]:
        conn.close(); return jsonify({"ok": False, "error": f"Already checked in at {t['checked_in_at'][11:16]}.", "checked_in_at": t["checked_in_at"]}), 409
    now = datetime.now().isoformat()
    conn.execute("UPDATE tickets SET checked_in_at=? WHERE id=?", (now, t["id"]))
    conn.commit(); conn.close()
    return jsonify({"ok": True, "message": f"{t['holder_name']} checked in. Enjoy the event!", "checked_in_at": now})


@app.route("/api/tickets/mine")
def api_my_tickets():
    user, err = require_login()
    if err: return err
    conn = get_db()
    rows = conn.execute("""SELECT t.code, t.amount, t.paid_at, t.checked_in_at, t.reference, e.id AS event_id, e.title, e.date, e.location, e.cover
                           FROM tickets t JOIN events e ON e.id=t.event_id
                           WHERE t.user_id=? AND t.status='paid' ORDER BY t.paid_at DESC""", (user["id"],)).fetchall()
    conn.close()
    return jsonify({"ok": True, "tickets": [dict(r, amount_label=naira(r["amount"])) for r in rows]})


@app.route("/api/tickets/sales")
def api_ticket_sales():
    user, err = require_login()
    if err: return err
    conn = get_db()
    events = conn.execute("SELECT id, title, date, price, capacity FROM events WHERE user_id=? AND price>0 ORDER BY id DESC", (user["id"],)).fetchall()
    out, total = [], 0
    for e in events:
        rows = conn.execute("""SELECT t.code, t.amount, t.paid_at, t.checked_in_at, u.id AS user_id, u.name, u.university
                               FROM tickets t JOIN users u ON u.id=t.user_id
                               WHERE t.event_id=? AND t.status='paid' ORDER BY t.paid_at DESC""", (e["id"],)).fetchall()
        revenue = sum(r["amount"] for r in rows)
        total += revenue
        out.append({**dict(e), "sold": len(rows), "checked_in": sum(1 for r in rows if r["checked_in_at"]),
                    "revenue": revenue, "revenue_label": naira(revenue), "buyers": [dict(r) for r in rows]})
    conn.close()
    return jsonify({"ok": True, "events": out, "total_label": naira(total), "mode": payments_mode()})


# ---------------- 4.3 PWA ----------------
@app.route("/manifest.webmanifest")
def web_manifest():
    data = {
        "name": SITE_NAME, "short_name": "Campus Connect", "id": "/",
        "description": "Events, study groups, notes, internships and an AI study assistant for students in Abuja.",
        "start_url": "/dashboard?source=pwa", "scope": "/", "display": "standalone",
        "background_color": "#052e22", "theme_color": "#047857", "orientation": "portrait-primary",
        "categories": ["education", "social", "productivity"], "lang": "en-NG",
        "icons": [
            {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {"src": "/static/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": "Internships", "url": "/internships", "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192"}]},
            {"name": "Campus Brain", "url": "/assistant", "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192"}]},
            {"name": "Messages", "url": "/messages", "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192"}]},
        ],
    }
    return Response(json.dumps(data), mimetype="application/manifest+json", headers={"Cache-Control": "public, max-age=3600"})


@app.route("/sw.js")
def service_worker():
    resp = send_from_directory(os.path.join(BASE_DIR, "static", "js"), "sw.js", mimetype="application/javascript", max_age=0)
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/offline")
def offline_page():
    return render_template("offline.html")


# ---------------- 4.5 SEO ----------------
@app.route("/robots.txt")
def robots_txt():
    lines = ["User-agent: *", "Allow: /", "Allow: /share/",
             "Disallow: /api/", "Disallow: /admin", "Disallow: /dashboard", "Disallow: /messages", "Disallow: /settings",
             "Disallow: /tickets", "Disallow: /pay/", "Disallow: /assistant",
             f"Sitemap: {request.url_root.rstrip('/')}/sitemap.xml"]
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    root = request.url_root.rstrip("/")
    urls = [(root + "/", "daily", "1.0", None), (root + "/register", "monthly", "0.6", None), (root + "/login", "monthly", "0.4", None)]
    conn = get_db()
    for t, table in (("event", "events"), ("group", "groups"), ("note", "notes")):
        for r in conn.execute(f"SELECT id, created_at FROM {table} ORDER BY id DESC LIMIT 500"):
            urls.append((f"{root}/share/{t}/{r['id']}", "weekly", "0.7", (r["created_at"] or "")[:10]))
    conn.close()
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, freq, prio, mod in urls:
        xml.append(f"  <url><loc>{loc}</loc>{f'<lastmod>{mod}</lastmod>' if mod else ''}<changefreq>{freq}</changefreq><priority>{prio}</priority></url>")
    xml.append("</urlset>")
    return Response("\n".join(xml), mimetype="application/xml")


@app.context_processor
def inject_site():
    return {"site_name": SITE_NAME, "payments_mode": payments_mode()}


# ---------------- 4.5 privacy-friendly analytics ----------------
def normalise_path(path):
    parts = path.rstrip("/").split("/") or [""]
    if len(parts) >= 3 and parts[1] in ("profile", "tickets", "pay"):
        return "/" + parts[1] + "/:id"
    return path if len(path) < 120 else path[:120]


@app.after_request
def record_page_view(response):
    """Counts page views without cookies or third-party scripts. Visitors are a daily-rotating salted hash
    (IP + browser + date + server secret), so nobody can be tracked across days."""
    try:
        if (request.method != "GET" or response.status_code != 200 or response.mimetype != "text/html"
                or request.path.startswith(("/api/", "/static/", "/admin", "/pay/", "/offline"))
                or request.headers.get("Purpose") == "prefetch" or request.headers.get("Sec-Purpose", "").startswith("prefetch")):
            return response
        ua = request.headers.get("User-Agent", "")
        if not ua or any(h in ua.lower() for h in BOT_HINTS) or app.testing:
            return response
        day = date.today().isoformat()
        visitor = hashlib.sha256(f"{app.secret_key}|{client_ip()}|{ua}|{day}".encode()).hexdigest()[:16]
        ref = request.headers.get("Referer", "")
        ref_host = urllib.parse.urlparse(ref).hostname or ""
        if ref_host and ref_host == request.host.split(":")[0]:
            ref_host = ""
        device = "mobile" if any(k in ua for k in ("Mobi", "Android", "iPhone")) else ("tablet" if "iPad" in ua else "desktop")
        conn = get_db()
        conn.execute("INSERT INTO page_views (day, path, visitor, referrer, device, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (day, normalise_path(request.path), visitor, ref_host[:100], device, datetime.now().isoformat()))
        conn.commit(); conn.close()
    except Exception as e:   # analytics must never break a page
        app.logger.debug("analytics skipped: %s", e)
    return response


@app.route("/api/admin/traffic")
def api_admin_traffic():
    _admin, err = require_admin()
    if err: return err
    conn = get_db()
    today = date.today()
    days = [(today - timedelta(days=i)).isoformat() for i in range(13, -1, -1)]
    rows = {r["day"]: r for r in conn.execute(
        "SELECT day, COUNT(*) views, COUNT(DISTINCT visitor) visitors FROM page_views WHERE day>=? GROUP BY day", (days[0],))}
    series = [{"date": d, "views": rows[d]["views"] if d in rows else 0, "visitors": rows[d]["visitors"] if d in rows else 0} for d in days]
    week = (today - timedelta(days=6)).isoformat()
    q = lambda sql, *a: [dict(r) for r in conn.execute(sql, a)]
    data = {
        "ok": True, "series": series,
        "totals": {
            "views_7d": conn.execute("SELECT COUNT(*) FROM page_views WHERE day>=?", (week,)).fetchone()[0],
            "visitors_7d": conn.execute("SELECT COUNT(DISTINCT visitor || day) FROM page_views WHERE day>=?", (week,)).fetchone()[0],
            "views_today": rows[today.isoformat()]["views"] if today.isoformat() in rows else 0,
            "all_time": conn.execute("SELECT COUNT(*) FROM page_views").fetchone()[0],
        },
        "pages": q("SELECT path AS label, COUNT(*) count FROM page_views WHERE day>=? GROUP BY path ORDER BY count DESC LIMIT 8", week),
        "referrers": q("SELECT CASE WHEN referrer='' THEN 'Direct / app' ELSE referrer END AS label, COUNT(*) count FROM page_views WHERE day>=? GROUP BY label ORDER BY count DESC LIMIT 6", week),
        "devices": q("SELECT device AS label, COUNT(*) count FROM page_views WHERE day>=? GROUP BY device ORDER BY count DESC", week),
    }
    conn.close()
    return jsonify(data)


migrate_phase4()

if _init_lock:                      # startup work done — let the next worker in
    fcntl.flock(_init_lock, fcntl.LOCK_UN)
    _init_lock.close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    print(f"\nAbuja Campus Connect (Phase 4) — http://127.0.0.1:{port}\n")
    app.run(host="0.0.0.0", port=port, debug=False)
