from __future__ import annotations

import hmac
import os
import re
import secrets
import sqlite3
import threading
from datetime import date, datetime
from functools import wraps
from pathlib import Path

import psycopg
from flask import (
    Flask,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from psycopg.rows import dict_row
from werkzeug.security import check_password_hash, generate_password_hash


PROJECT_ROOT = Path(__file__).resolve().parent
INSTANCE_DIR = PROJECT_ROOT / "instance"
IS_VERCEL = os.environ.get("VERCEL") == "1"
DATABASE_URL = (
    os.environ.get("DATABASE_URL")
    or os.environ.get("POSTGRES_URL")
    or os.environ.get("NEON_DATABASE_URL")
)

if not IS_VERCEL:
    INSTANCE_DIR.mkdir(exist_ok=True)


def _get_local_secret() -> str:
    secret_path = INSTANCE_DIR / "session_secret"
    try:
        with secret_path.open("x", encoding="utf-8") as secret_file:
            secret_file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return secret_path.read_text(encoding="utf-8").strip()


secret_key = os.environ.get("INVESTORS_SECRET_KEY") or os.environ.get("SECRET_KEY")
if IS_VERCEL and not DATABASE_URL:
    raise RuntimeError("Set DATABASE_URL to your Neon PostgreSQL connection string.")
if IS_VERCEL and not secret_key:
    raise RuntimeError("Set INVESTORS_SECRET_KEY to a persistent secret on Vercel.")
if not secret_key:
    secret_key = _get_local_secret()


app = Flask(__name__, instance_path=str(INSTANCE_DIR))
app.config.update(
    DATABASE=str(INSTANCE_DIR / "investors.sqlite3"),
    DATABASE_URL=DATABASE_URL,
    SECRET_KEY=secret_key,
    ADMIN_SETUP_TOKEN=os.environ.get("ADMIN_SETUP_TOKEN"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=IS_VERCEL or os.environ.get("INVESTORS_HTTPS_ONLY") == "1",
)


class DatabaseConnection:
    def __init__(self, connection, *, is_postgres: bool):
        self.connection = connection
        self.is_postgres = is_postgres

    def execute(self, query: str, parameters=()):
        if self.is_postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, parameters)

    def commit(self) -> None:
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


def _connect_database() -> DatabaseConnection:
    if app.config.get("DATABASE_URL"):
        connection = psycopg.connect(
            app.config["DATABASE_URL"],
            connect_timeout=10,
            row_factory=dict_row,
        )
        return DatabaseConnection(connection, is_postgres=True)

    connection = sqlite3.connect(app.config["DATABASE"], timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return DatabaseConnection(connection, is_postgres=False)


def get_db() -> DatabaseConnection:
    if "db" not in g:
        g.db = _connect_database()
    return g.db


@app.teardown_appcontext
def close_db(_error: BaseException | None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_database() -> None:
    db = _connect_database()
    id_definition = "SERIAL PRIMARY KEY" if db.is_postgres else "INTEGER PRIMARY KEY"
    timestamp_type = "TIMESTAMPTZ" if db.is_postgres else "TEXT"
    try:
        schema = [
            f"""
            CREATE TABLE IF NOT EXISTS admins (
                id {id_definition},
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at {timestamp_type} NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS members (
                id {id_definition},
                name TEXT NOT NULL UNIQUE,
                initials TEXT NOT NULL,
                savings INTEGER,
                accent_color TEXT NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS contributions (
                id {id_definition},
                member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
                month TEXT NOT NULL,
                amount INTEGER NOT NULL CHECK (amount >= 0),
                UNIQUE(member_id, month)
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS meetings (
                year INTEGER PRIMARY KEY,
                host TEXT NOT NULL,
                host_role TEXT NOT NULL,
                group_name TEXT NOT NULL,
                group_description TEXT NOT NULL,
                location TEXT NOT NULL,
                meeting_date TEXT NOT NULL DEFAULT ''
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS announcements (
                id {id_definition},
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                published INTEGER NOT NULL DEFAULT 1,
                created_at {timestamp_type} NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS rsvps (
                id {id_definition},
                year INTEGER NOT NULL REFERENCES meetings(year) ON DELETE CASCADE,
                name TEXT NOT NULL,
                contact TEXT NOT NULL,
                attendance TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at {timestamp_type} NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(year, contact)
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS contact_messages (
                id {id_definition},
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                subject TEXT NOT NULL,
                message TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'New',
                created_at {timestamp_type} NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
        ]
        for statement in schema:
            db.execute(statement)

        seeded_members = [
            ("Jaffar Wesonga", "JW", 1700, "#8b4c39"),
            ("Erick Ouma", "EO", 400, "#277a70"),
            ("Brian Osimbo", "BO", 0, "#5e4d9c"),
            ("Omar Murunga", "OM", 0, "#93631b"),
            ("Diana Beatrice", "DB", 1300, "#325f99"),
            ("Stephen Oduor", "SO", 700, "#a34061"),
            ("Esther Bochaberi", "EB", None, "#4a7c3d"),
            ("Razia Ibrahim", "RI", 400, "#ad512e"),
            ("Janet Wangatia", "JW", 0, "#526172"),
            ("Antony Ogutu", "AO", 400, "#756033"),
            ("Zainab Mukulo", "ZM", 700, "#286f80"),
            ("Ummi Kweya", "UK", 800, "#783f78"),
        ]
        for name, initials, savings, accent_color in seeded_members:
            db.execute(
                """
                INSERT INTO members (name, initials, savings, accent_color)
                VALUES (?, ?, ?, ?)
                ON CONFLICT DO NOTHING
                """,
                (name, initials, savings, accent_color),
            )

        member_rows = db.execute("SELECT id FROM members").fetchall()
        for member in member_rows:
            for year in (2025, 2026):
                last_month = 12 if year == 2025 else 11
                for month_number in range(1, last_month + 1):
                    month = f"{year}-{month_number:02d}"
                    db.execute(
                        """
                        INSERT INTO contributions (member_id, month, amount)
                        VALUES (?, ?, 5000)
                        ON CONFLICT DO NOTHING
                        """,
                        (member["id"], month),
                    )

        db.execute(
            """
            INSERT INTO settings (key, value) VALUES ('monthly_contribution', '5000')
            ON CONFLICT DO NOTHING
            """
        )
        db.execute(
            """
            INSERT INTO meetings
                (year, host, host_role, group_name, group_description, location, meeting_date)
            VALUES (2026, 'Ummi Kweya', 'Group Secretary', 'The Moguls',
                    'The upcoming junior school deputies and senior teachers',
                    'Nambale, Busia County', '2026-12-19')
            ON CONFLICT DO NOTHING
            """
        )
        db.execute(
            "UPDATE meetings SET meeting_date = '2026-12-19' WHERE year = 2026 AND meeting_date = ''"
        )
        db.execute(
            """
            INSERT INTO announcements (title, body)
            SELECT 'Annual meeting date',
                   'The annual meeting will take place on 19 December 2026 in Nambale, Busia County.'
            WHERE NOT EXISTS (
                SELECT 1 FROM announcements WHERE title = 'Annual meeting date'
            )
            """
        )
        db.commit()
    finally:
        db.close()


@app.before_request
def protect_post_requests() -> None:
    session.setdefault("csrf_token", secrets.token_urlsafe(32))
    if request.method == "POST":
        supplied_token = request.form.get("csrf_token") or request.headers.get(
            "X-CSRF-Token", ""
        )
        expected_token = session.get("csrf_token", "")
        if not expected_token or not hmac.compare_digest(supplied_token, expected_token):
            abort(400, description="The form expired. Refresh the page and try again.")


@app.context_processor
def template_context() -> dict[str, str]:
    return {"csrf_token": session.get("csrf_token", "")}


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)

    return wrapped_view


def local_setup_request() -> bool:
    return request.remote_addr in {"127.0.0.1", "::1"}


def admin_setup_authorized() -> bool:
    if local_setup_request():
        return True
    setup_token = app.config.get("ADMIN_SETUP_TOKEN")
    if not setup_token:
        return False
    if request.method == "GET":
        return True
    supplied_token = request.form.get("setup_token", "")
    return bool(supplied_token) and hmac.compare_digest(supplied_token, setup_token)


_database_initialized = False
_database_init_lock = threading.Lock()


@app.before_request
def ensure_database_initialized() -> None:
    global _database_initialized
    if _database_initialized:
        return
    with _database_init_lock:
        if not _database_initialized:
            init_database()
            _database_initialized = True


def get_public_data() -> dict:
    db = get_db()
    members = db.execute(
        """
        SELECT m.id, m.name, m.initials, m.savings, m.accent_color,
               COALESCE(SUM(c.amount), 0) AS contributed
        FROM members AS m
        LEFT JOIN contributions AS c ON c.member_id = m.id
        GROUP BY m.id
        ORDER BY m.id
        """
    ).fetchall()
    monthly_rows = db.execute(
        """
        SELECT month, SUM(amount) AS total
        FROM contributions
        GROUP BY month
        ORDER BY month
        """
    ).fetchall()
    expected_monthly = int(
        db.execute(
            "SELECT value FROM settings WHERE key = 'monthly_contribution'"
        ).fetchone()["value"]
    )
    latest_month = monthly_rows[-1]["month"] if monthly_rows else None
    latest_total = monthly_rows[-1]["total"] if monthly_rows else 0
    meetings = db.execute("SELECT * FROM meetings ORDER BY year DESC").fetchall()
    announcements = db.execute(
        """
        SELECT id, title, body, created_at
        FROM announcements
        WHERE published = 1
        ORDER BY created_at DESC, id DESC
        LIMIT 10
        """
    ).fetchall()

    return {
        "csrfToken": session["csrf_token"],
        "members": [
            {
                "id": row["id"],
                "name": row["name"],
                "initials": row["initials"],
                "savings": row["savings"],
                "accentColor": row["accent_color"],
                "contributed": row["contributed"],
            }
            for row in members
        ],
        "summary": {
            "monthlyContribution": expected_monthly,
            "monthlyGroupTotal": latest_total,
            "totalContributions": sum(row["total"] for row in monthly_rows),
            "throughMonth": latest_month,
            "months": [{"month": row["month"], "total": row["total"]} for row in monthly_rows],
        },
        "meeting": dict(meetings[0]) if meetings else None,
        "meetings": [dict(row) for row in meetings],
        "announcements": [dict(row) for row in announcements],
    }


def valid_amount(raw_value: str, *, allow_empty: bool = False) -> int | None:
    if allow_empty and raw_value == "":
        return None
    if not raw_value.isdigit():
        raise ValueError("Enter a whole number amount.")
    amount = int(raw_value)
    if amount > 9_000_000_000_000:
        raise ValueError("Amount is too large.")
    return amount


def form_text(field: str, label: str, max_length: int, *, required: bool = True) -> str:
    value = request.form.get(field, "").strip()
    if required and not value:
        raise ValueError(f"{label} is required.")
    if len(value) > max_length:
        raise ValueError(f"{label} must be {max_length} characters or fewer.")
    return value


@app.get("/")
@app.get("/index.html")
def home():
    return send_from_directory(PROJECT_ROOT, "index.html")


@app.get("/officials")
@app.get("/officials/")
@app.get("/officials.html")
def officials():
    return send_from_directory(PROJECT_ROOT, "officials.html")


@app.get("/members")
@app.get("/members/")
@app.get("/members.html")
def members():
    return send_from_directory(PROJECT_ROOT, "members.html")


@app.get("/contact")
@app.get("/contact/")
def contact():
    return send_from_directory(PROJECT_ROOT, "contact.html")


@app.get("/style.css")
def stylesheet():
    return send_from_directory(PROJECT_ROOT, "style.css")


@app.get("/script.js")
def script():
    return send_from_directory(PROJECT_ROOT, "script.js")


@app.get("/api/public-data")
def public_data():
    return jsonify(get_public_data())


@app.get("/api/csrf")
def csrf_token():
    return jsonify({"csrfToken": session["csrf_token"]})


@app.post("/api/contact")
def submit_contact():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    subject = str(data.get("subject", "")).strip()
    message = str(data.get("message", "")).strip()
    if not name or len(name) > 100:
        return jsonify(error="Enter your name (up to 100 characters)."), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 254:
        return jsonify(error="Enter a valid email address."), 400
    if not subject or len(subject) > 120:
        return jsonify(error="Enter a subject (up to 120 characters)."), 400
    if not message or len(message) > 4000:
        return jsonify(error="Enter a message (up to 4,000 characters)."), 400
    get_db().execute(
        "INSERT INTO contact_messages (name, email, subject, message) VALUES (?, ?, ?, ?)",
        (name, email, subject, message),
    )
    get_db().commit()
    return jsonify(message="Thanks. Your message has been sent to the group administrators.")


@app.post("/api/rsvp")
def submit_rsvp():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name", "")).strip()
    contact = str(data.get("contact", "")).strip()
    attendance = str(data.get("attendance", "")).strip()
    note = str(data.get("note", "")).strip()
    try:
        year = int(data.get("year", ""))
    except (TypeError, ValueError):
        return jsonify(error="Choose a valid meeting year."), 400
    meeting = get_db().execute("SELECT year FROM meetings WHERE year = ?", (year,)).fetchone()
    if not meeting:
        return jsonify(error="That meeting is no longer available for RSVP."), 404
    if not name or len(name) > 100:
        return jsonify(error="Enter your name (up to 100 characters)."), 400
    if not contact or len(contact) > 254:
        return jsonify(error="Enter a phone number or email address."), 400
    if attendance not in {"Yes", "No", "Maybe"}:
        return jsonify(error="Choose Yes, No, or Maybe."), 400
    if len(note) > 500:
        return jsonify(error="Your note must be 500 characters or fewer."), 400
    get_db().execute(
        """
        INSERT INTO rsvps (year, name, contact, attendance, note)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(year, contact) DO UPDATE SET
            name = excluded.name,
            attendance = excluded.attendance,
            note = excluded.note,
            created_at = CURRENT_TIMESTAMP
        """,
        (year, name, contact, attendance, note),
    )
    get_db().commit()
    return jsonify(message="Your RSVP has been recorded. Thank you.")


@app.get("/admin")
def admin_index():
    if get_db().execute("SELECT 1 FROM admins LIMIT 1").fetchone():
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("admin_setup"))


@app.route("/admin/setup", methods=["GET", "POST"])
def admin_setup():
    if get_db().execute("SELECT 1 FROM admins LIMIT 1").fetchone():
        return redirect(url_for("admin_login"))
    if not admin_setup_authorized():
        abort(403)
    if request.method == "POST":
        try:
            username = form_text("username", "Username", 80)
            password = form_text("password", "Password", 256)
            confirm = form_text("confirm_password", "Password confirmation", 256)
            if len(username) < 3:
                raise ValueError("Username must be at least 3 characters.")
            if len(password) < 12:
                raise ValueError("Password must be at least 12 characters.")
            if password != confirm:
                raise ValueError("The password confirmation does not match.")
            get_db().execute(
                "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
                (username, generate_password_hash(password)),
            )
            get_db().commit()
            flash("Administrator created. Please sign in.", "success")
            return redirect(url_for("admin_login"))
        except ValueError as error:
            flash(str(error), "error")
    return render_template(
        "admin_setup.html",
        requires_setup_token=not local_setup_request(),
    )


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if not get_db().execute("SELECT 1 FROM admins LIMIT 1").fetchone():
        return redirect(url_for("admin_setup"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        admin = get_db().execute(
            "SELECT id, username, password_hash FROM admins WHERE username = ?",
            (username,),
        ).fetchone()
        if admin and check_password_hash(admin["password_hash"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin_dashboard"))
        flash("The username or password was not recognized.", "error")
    return render_template("admin_login.html")


@app.post("/admin/logout")
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.get("/admin/dashboard")
@admin_required
def admin_dashboard():
    db = get_db()
    members_rows = db.execute("SELECT * FROM members ORDER BY id").fetchall()
    meetings_rows = db.execute("SELECT * FROM meetings ORDER BY year DESC").fetchall()
    current_meeting = meetings_rows[0] if meetings_rows else None
    announcements = db.execute(
        "SELECT * FROM announcements ORDER BY created_at DESC, id DESC"
    ).fetchall()
    rsvps = db.execute(
        "SELECT * FROM rsvps ORDER BY created_at DESC, id DESC LIMIT 100"
    ).fetchall()
    messages = db.execute(
        "SELECT * FROM contact_messages ORDER BY created_at DESC, id DESC LIMIT 100"
    ).fetchall()
    monthly_contribution = db.execute(
        "SELECT value FROM settings WHERE key = 'monthly_contribution'"
    ).fetchone()["value"]
    monthly_records = db.execute(
        """
        SELECT c.month, SUM(c.amount) AS total, COUNT(*) AS member_count
        FROM contributions AS c
        GROUP BY c.month
        ORDER BY c.month DESC
        LIMIT 18
        """
    ).fetchall()
    latest_month = db.execute(
        "SELECT MAX(month) AS month FROM contributions"
    ).fetchone()["month"]
    return render_template(
        "admin_dashboard.html",
        members=members_rows,
        meetings=meetings_rows,
        meeting=current_meeting,
        announcements=announcements,
        rsvps=rsvps,
        messages=messages,
        monthly_contribution=monthly_contribution,
        monthly_records=monthly_records,
        latest_month=latest_month or "",
        public_data=get_public_data(),
        username=session.get("admin_username", ""),
    )


@app.post("/admin/members/add")
@admin_required
def admin_add_member():
    try:
        name = form_text("name", "Member name", 100)
        savings = valid_amount(request.form.get("savings", ""), allow_empty=True)
        initials = "".join(part[0] for part in name.split()[:2]).upper()
        palette = [
            "#8b4c39", "#277a70", "#5e4d9c", "#93631b", "#325f99", "#a34061",
            "#4a7c3d", "#ad512e", "#526172", "#756033", "#286f80", "#783f78",
        ]
        count = get_db().execute("SELECT COUNT(*) AS count FROM members").fetchone()["count"]
        accent_color = palette[count % len(palette)]
        if count >= len(palette):
            accent_color = f"hsl({(count * 137.508) % 360:.1f} 48% 38%)"
        get_db().execute(
            "INSERT INTO members (name, initials, savings, accent_color) VALUES (?, ?, ?, ?)",
            (name, initials, savings, accent_color),
        )
        get_db().commit()
        flash(f"Added {name}.", "success")
    except (ValueError, sqlite3.IntegrityError, psycopg.IntegrityError) as error:
        flash(str(error) or "That member could not be added.", "error")
    return redirect(url_for("admin_dashboard") + "#members")


@app.post("/admin/members/<int:member_id>/update")
@admin_required
def admin_update_member(member_id: int):
    try:
        name = form_text("name", "Member name", 100)
        savings = valid_amount(request.form.get("savings", ""), allow_empty=True)
        initials = "".join(part[0] for part in name.split()[:2]).upper()
        cursor = get_db().execute(
            "UPDATE members SET name = ?, initials = ?, savings = ? WHERE id = ?",
            (name, initials, savings, member_id),
        )
        if cursor.rowcount == 0:
            abort(404)
        get_db().commit()
        flash(f"Updated {name}.", "success")
    except (ValueError, sqlite3.IntegrityError, psycopg.IntegrityError) as error:
        flash(str(error) or "That member could not be updated.", "error")
    return redirect(url_for("admin_dashboard") + "#members")


@app.post("/admin/contributions")
@admin_required
def admin_record_contribution():
    try:
        member_id = int(request.form.get("member_id", ""))
        month = form_text("month", "Contribution month", 7)
        datetime.strptime(month, "%Y-%m")
        amount = valid_amount(request.form.get("amount", ""))
        member = get_db().execute(
            "SELECT id FROM members WHERE id = ?", (member_id,)
        ).fetchone()
        if not member:
            raise ValueError("Choose a valid member.")
        get_db().execute(
            """
            INSERT INTO contributions (member_id, month, amount)
            VALUES (?, ?, ?)
            ON CONFLICT(member_id, month) DO UPDATE SET amount = excluded.amount
            """,
            (member_id, month, amount),
        )
        get_db().commit()
        flash("Contribution saved.", "success")
    except (ValueError, TypeError) as error:
        flash(str(error) or "Enter a valid contribution.", "error")
    return redirect(url_for("admin_dashboard") + "#contributions")


@app.post("/admin/settings/contribution")
@admin_required
def admin_update_monthly_contribution():
    try:
        amount = valid_amount(request.form.get("monthly_contribution", ""))
        get_db().execute(
            "UPDATE settings SET value = ? WHERE key = 'monthly_contribution'",
            (str(amount),),
        )
        get_db().commit()
        flash("Monthly contribution setting saved.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("admin_dashboard") + "#contributions")


@app.post("/admin/meetings")
@admin_required
def admin_save_meeting():
    try:
        year = int(request.form.get("year", ""))
        if year < 2020 or year > 2100:
            raise ValueError("Enter a valid meeting year.")
        host = form_text("host", "Host", 100)
        host_role = form_text("host_role", "Host role", 100)
        group_name = form_text("group_name", "Group name", 100)
        group_description = form_text("group_description", "Group description", 300)
        location = form_text("location", "Location", 200)
        meeting_date = form_text("meeting_date", "Meeting date", 30, required=False)
        if meeting_date:
            date.fromisoformat(meeting_date)
        get_db().execute(
            """
            INSERT INTO meetings
                (year, host, host_role, group_name, group_description, location, meeting_date)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(year) DO UPDATE SET
                host = excluded.host,
                host_role = excluded.host_role,
                group_name = excluded.group_name,
                group_description = excluded.group_description,
                location = excluded.location,
                meeting_date = excluded.meeting_date
            """,
            (year, host, host_role, group_name, group_description, location, meeting_date),
        )
        get_db().commit()
        flash(f"Meeting details for {year} saved.", "success")
    except (ValueError, TypeError) as error:
        flash(str(error) or "Enter valid meeting details.", "error")
    return redirect(url_for("admin_dashboard") + "#meetings")


@app.post("/admin/announcements")
@admin_required
def admin_add_announcement():
    try:
        title = form_text("title", "Announcement title", 120)
        body = form_text("body", "Announcement", 2000)
        get_db().execute(
            "INSERT INTO announcements (title, body) VALUES (?, ?)", (title, body)
        )
        get_db().commit()
        flash("Announcement published.", "success")
    except ValueError as error:
        flash(str(error), "error")
    return redirect(url_for("admin_dashboard") + "#announcements")


@app.post("/admin/announcements/<int:announcement_id>/delete")
@admin_required
def admin_delete_announcement(announcement_id: int):
    get_db().execute("DELETE FROM announcements WHERE id = ?", (announcement_id,))
    get_db().commit()
    flash("Announcement removed.", "success")
    return redirect(url_for("admin_dashboard") + "#announcements")


@app.post("/admin/messages/<int:message_id>/status")
@admin_required
def admin_update_message_status(message_id: int):
    status = request.form.get("status", "")
    if status not in {"New", "Reviewed", "Resolved"}:
        abort(400, description="Choose a valid message status.")
    cursor = get_db().execute(
        "UPDATE contact_messages SET status = ? WHERE id = ?", (status, message_id)
    )
    if cursor.rowcount == 0:
        abort(404)
    get_db().commit()
    return redirect(url_for("admin_dashboard") + "#messages")


@app.get("/health")
def health():
    return {"status": "ok"}


if not IS_VERCEL:
    init_database()
    _database_initialized = True


if __name__ == "__main__":
    app.run(debug=False)
