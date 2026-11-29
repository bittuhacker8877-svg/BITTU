import os
import sqlite3
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")
app = Flask(__name__, template_folder=TEMPLATE_DIR, static_folder=STATIC_DIR)
app.secret_key = os.environ.get("FLASK_SECRET", "change-this-secret-before-deploy")
DB_PATH = os.environ.get("DATABASE_PATH", "web_dashboard.db")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "change-this-password")

def connect():
    con = sqlite3.connect(DB_PATH)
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

def admin_only(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapped

@app.route("/")
def index():
    with connect() as con:
        requests_count = con.execute("SELECT COUNT(*) n FROM guild_requests").fetchone()["n"]
        members_count = con.execute("SELECT COUNT(*) n FROM members").fetchone()["n"]
        recent = con.execute("SELECT * FROM guild_requests ORDER BY id DESC LIMIT 5").fetchall()
        leaders = con.execute("SELECT * FROM members ORDER BY glory DESC LIMIT 5").fetchall()
    return render_template("index.html", requests_count=requests_count,
                           members_count=members_count, recent=recent, leaders=leaders)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if request.form.get("password", "") == ADMIN_PASSWORD:
            session["admin"] = True
            return redirect(url_for("admin"))
        flash("Password galat hai.")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin", methods=["GET", "POST"])
@admin_only
def admin():
    if request.method == "POST":
        uid = request.form.get("uid", "").strip()
        name = request.form.get("name", "").strip()
        try:
            glory = max(0, int(request.form.get("glory", "0")))
        except ValueError:
            glory = 0
        if uid and name:
            with connect() as con:
                con.execute("""INSERT INTO members(uid,name,glory) VALUES(?,?,?)
                ON CONFLICT(uid) DO UPDATE SET name=excluded.name, glory=excluded.glory""",
                (uid, name, glory))
            flash("Member save ho gaya.")
        else:
            flash("UID aur player name dono zaroori hain.")
        return redirect(url_for("admin"))
    with connect() as con:
        members = con.execute("SELECT * FROM members ORDER BY glory DESC").fetchall()
    return render_template("admin.html", members=members)

@app.route("/guild-request", methods=["GET", "POST"])
@admin_only
def guild_request():
    if request.method == "POST":
        uid = request.form.get("guild_uid", "").strip()
        kind = request.form.get("request_type", "Guild join request").strip()
        note = request.form.get("note", "").strip()
        if not uid or len(uid) > 40:
            flash("Valid Guild UID enter karein (maximum 40 characters).")
        else:
            with connect() as con:
                con.execute("INSERT INTO guild_requests(guild_uid,request_type,note) VALUES(?,?,?)",
                            (uid, kind, note[:500]))
            flash("Request record save ho gaya. Game mein request send nahi hui.")
        return redirect(url_for("guild_request"))
    with connect() as con:
        records = con.execute("SELECT * FROM guild_requests ORDER BY id DESC LIMIT 100").fetchall()
    return render_template("requests.html", records=records)

@app.route("/request-status/<int:request_id>", methods=["POST"])
@admin_only
def request_status(request_id):
    status = request.form.get("status", "")
    allowed = {"Pending manual action", "Completed manually", "Cancelled"}
    if status in allowed:
        with connect() as con:
            con.execute("UPDATE guild_requests SET status=? WHERE id=?", (status, request_id))
    return redirect(url_for("guild_request"))

@app.route("/delete-member/<uid>", methods=["POST"])
@admin_only
def delete_member(uid):
    with connect() as con:
        con.execute("DELETE FROM members WHERE uid=?", (uid,))
    flash("Member delete ho gaya.")
    return redirect(url_for("admin"))

@app.route("/health")
def health():
    return {"status": "ok"}

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
