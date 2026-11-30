
import os
import json
import sqlite3
import secrets
from functools import wraps
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, jsonify
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = Flask(
    __name__,
    template_folder=TEMPLATE_DIR,
    static_folder=STATIC_DIR
)

app.secret_key = os.environ.get(
    "FLASK_SECRET",
    "change-this-secret-before-deploy"
)

DB_PATH = os.environ.get(
    "DATABASE_PATH",
    os.path.join(BASE_DIR, "web_dashboard.db")
)

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "BITTU")

app.config.update(
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get(
        "COOKIE_SECURE", "0"
    ) == "1"
)


# =====================================
# DATABASE
# =====================================

def connect():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    return con


def init_db():

    with connect() as con:

        con.execute("""
        CREATE TABLE IF NOT EXISTS guild_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_uid TEXT NOT NULL,
            request_type TEXT NOT NULL,
            note TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Pending manual action',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS members (
            uid TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            glory INTEGER NOT NULL DEFAULT 0
        )
        """)

        con.execute("""
        CREATE TABLE IF NOT EXISTS guest_accounts (
            uid TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Add squad_no to existing database.
        columns = {
            row["name"]
            for row in con.execute(
                "PRAGMA table_info(guest_accounts)"
            ).fetchall()
        }

        if "squad_no" not in columns:
            con.execute("""
                ALTER TABLE guest_accounts
                ADD COLUMN squad_no INTEGER
            """)

        # Assign old imported UIDs to permanent squads.
        pending = con.execute("""
            SELECT uid
            FROM guest_accounts
            WHERE squad_no IS NULL
            ORDER BY rowid
        """).fetchall()

        for account in pending:

            maximum = con.execute("""
                SELECT COALESCE(MAX(squad_no), 0)
                FROM guest_accounts
            """).fetchone()[0]

            if maximum == 0:
                squad = 1
            else:
                count = con.execute("""
                    SELECT COUNT(*)
                    FROM guest_accounts
                    WHERE squad_no = ?
                """, (maximum,)).fetchone()[0]

                squad = maximum if count < 4 else maximum + 1

            con.execute("""
                UPDATE guest_accounts
                SET squad_no = ?
                WHERE uid = ?
            """, (squad, account["uid"]))


# =====================================
# ADMIN SECURITY
# =====================================

def admin_only(fn):

    @wraps(fn)
    def wrapped(*args, **kwargs):

        if not session.get("admin"):
            return redirect(url_for("login"))

        return fn(*args, **kwargs)

    return wrapped


# =====================================
# HOME DASHBOARD
# =====================================

@app.route("/")
def index():

    with connect() as con:

        requests_count = con.execute("""
            SELECT COUNT(*) FROM guild_requests
        """).fetchone()[0]

        members_count = con.execute("""
            SELECT COUNT(*) FROM members
        """).fetchone()[0]

        guests_count = con.execute("""
            SELECT COUNT(*) FROM guest_accounts
        """).fetchone()[0]

        recent = con.execute("""
            SELECT *
            FROM guild_requests
            ORDER BY id DESC
            LIMIT 5
        """).fetchall()

        leaders = con.execute("""
            SELECT *
            FROM members
            ORDER BY glory DESC
            LIMIT 5
        """).fetchall()

    return render_template(
        "index.html",
        requests_count=requests_count,
        members_count=members_count,
        guests_count=guests_count,
        recent=recent,
        leaders=leaders
    )


# =====================================
# LOGIN
# =====================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        password = request.form.get("password", "")

        if secrets.compare_digest(password, ADMIN_PASSWORD):

            session.clear()
            session["admin"] = True

            return redirect(url_for("admin"))

        flash("Password galat hai.")

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("index"))


# =====================================
# ADMIN / MEMBERS
# =====================================

@app.route("/admin", methods=["GET", "POST"])
@admin_only
def admin():

    if request.method == "POST":

        uid = request.form.get("uid", "").strip()
        name = request.form.get("name", "").strip()

        try:
            glory = max(
                0,
                int(request.form.get("glory", "0"))
            )
        except (ValueError, TypeError):
            glory = 0

        if not uid or not name or len(uid) > 40 or len(name) > 80:

            flash("Valid UID aur player name enter karein.")

            return redirect(url_for("admin"))

        with connect() as con:

            con.execute("""
                INSERT INTO members(uid, name, glory)
                VALUES(?,?,?)

                ON CONFLICT(uid)
                DO UPDATE SET
                    name=excluded.name,
                    glory=excluded.glory
            """, (uid, name, glory))

        flash("Member save ho gaya.")

        return redirect(url_for("admin"))

    with connect() as con:

        members = con.execute("""
            SELECT *
            FROM members
            ORDER BY glory DESC
        """).fetchall()

    return render_template(
        "admin.html",
        members=members
    )


@app.route("/delete-member/<uid>", methods=["POST"])
@admin_only
def delete_member(uid):

    with connect() as con:

        con.execute(
            "DELETE FROM members WHERE uid=?",
            (uid,)
        )

    flash("Member delete ho gaya.")

    return redirect(url_for("admin"))


# =====================================
# GUILD REQUEST
# =====================================

@app.route("/guild-request", methods=["GET", "POST"])
@admin_only
def guild_request():

    if request.method == "POST":

        uid = request.form.get(
            "guild_uid", ""
        ).strip()

        kind = request.form.get(
            "request_type",
            "Guild join request"
        ).strip()

        note = request.form.get(
            "note", ""
        ).strip()

        if not uid or len(uid) > 40:

            flash("Valid Guild UID enter karein.")

            return redirect(url_for("guild_request"))

        with connect() as con:

            con.execute("""
                INSERT INTO guild_requests(
                    guild_uid,
                    request_type,
                    note
                )
                VALUES(?,?,?)
            """, (uid, kind[:80], note[:500]))

        flash(
            "Guild request record save ho gaya. "
            "Game mein automatic request nahi bheji gayi."
        )

        return redirect(url_for("guild_request"))

    with connect() as con:

        records = con.execute("""
            SELECT *
            FROM guild_requests
            ORDER BY id DESC
            LIMIT 100
        """).fetchall()

    return render_template(
        "requests.html",
        records=records
    )


@app.route("/request-status/<int:request_id>", methods=["POST"])
@admin_only
def request_status(request_id):

    status = request.form.get("status", "")

    allowed = {
        "Pending manual action",
        "Completed manually",
        "Cancelled"
    }

    if status in allowed:

        with connect() as con:

            con.execute("""
                UPDATE guild_requests
                SET status=?
                WHERE id=?
            """, (status, request_id))

    return redirect(url_for("guild_request"))


# =====================================
# GUEST IMPORT AND SQUAD SYSTEM
# =====================================

def get_next_squad(con):

    maximum = con.execute("""
        SELECT COALESCE(MAX(squad_no), 0)
        FROM guest_accounts
    """).fetchone()[0]

    if maximum == 0:
        return 1

    count = con.execute("""
        SELECT COUNT(*)
        FROM guest_accounts
        WHERE squad_no=?
    """, (maximum,)).fetchone()[0]

    if count < 4:
        return maximum

    return maximum + 1


@app.route("/guest-import", methods=["GET", "POST"])
@admin_only
def guest_import():

    if request.method == "POST":

        files = request.files.getlist("guest_files")

        if not files or all(not f.filename for f in files):

            flash("Pehle DAT files select karein.")

            return redirect(url_for("guest_import"))

        added = 0
        duplicate = 0
        failed = 0

        for file in files:

            filename = os.path.basename(
                file.filename or ""
            )

            if not filename.lower().endswith(".dat"):

                failed += 1
                continue

            try:

                raw = file.read(
                    2 * 1024 * 1024 + 1
                )

                if len(raw) > 2 * 1024 * 1024:

                    failed += 1
                    continue

                data = json.loads(
                    raw.decode("utf-8")
                )

                if not isinstance(data, dict):

                    failed += 1
                    continue

                info = data.get(
                    "guest_account_info", {}
                )

                if not isinstance(info, dict):

                    failed += 1
                    continue

                # Only UID is imported.
                # Guest passwords are never read or stored.

                uid = str(
                    info.get(
                        "com.garena.msdk.guest_uid",
                        ""
                    )
                ).strip()

                if not uid.isdigit() or len(uid) > 30:

                    failed += 1
                    continue

                with connect() as con:

                    # Lock database while assigning a squad.
                    con.execute("BEGIN IMMEDIATE")

                    existing = con.execute("""
                        SELECT uid
                        FROM guest_accounts
                        WHERE uid=?
                    """, (uid,)).fetchone()

                    if existing:

                        duplicate += 1
                        continue

                    squad = get_next_squad(con)

                    con.execute("""
                        INSERT INTO guest_accounts(
                            uid,
                            source_file,
                            squad_no
                        )
                        VALUES(?,?,?)
                    """, (uid, filename, squad))

                    added += 1

            except (
                ValueError,
                UnicodeDecodeError,
                AttributeError,
                TypeError,
                sqlite3.Error
            ):

                failed += 1

        flash(
            f"Added: {added} | "
            f"Duplicate: {duplicate} | "
            f"Failed: {failed}"
        )

        return redirect(url_for("guest_import"))

    # DISPLAY SQUADS

    with connect() as con:

        rows = con.execute("""
            SELECT
                uid,
                source_file,
                created_at,
                squad_no

            FROM guest_accounts

            WHERE squad_no IS NOT NULL

            ORDER BY squad_no, rowid
        """).fetchall()

        total_guests = con.execute("""
            SELECT COUNT(*)
            FROM guest_accounts
        """).fetchone()[0]

    grouped = {}

    for account in rows:

        number = account["squad_no"]

        if number not in grouped:
            grouped[number] = []

        grouped[number].append(account)

    squads = []

    for number, accounts in grouped.items():

        # Only complete squads are displayed.
        if len(accounts) == 4:

            squads.append({
                "number": number,
                "accounts": accounts
            })

    return render_template(
        "guest_import.html",
        squads=squads,
        total_guests=total_guests
    )


# =====================================
# DELETE GUEST UID
# =====================================

@app.route("/delete-guest/<uid>", methods=["POST"])
@admin_only
def delete_guest(uid):

    with connect() as con:

        con.execute("""
            DELETE FROM guest_accounts
            WHERE uid=?
        """, (uid,))

    flash("Guest UID record delete ho gaya.")

    return redirect(url_for("guest_import"))


# =====================================
# HEALTH CHECK
# =====================================

@app.route("/health")
def health():

    return jsonify({
        "status": "ok",
        "database": "connected"
    })


# =====================================
# ERROR HANDLING
# =====================================

@app.errorhandler(413)
def file_too_large(error):

    flash("File size limit 2 MB hai.")

    return redirect(url_for("guest_import"))


# =====================================
# INITIALIZE DATABASE
# =====================================

init_db()


# =====================================
# START APPLICATION
# =====================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=False
        )
                
