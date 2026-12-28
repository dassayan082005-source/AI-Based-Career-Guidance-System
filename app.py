
import io
import json
import os
import re
import random
import sqlite3
from datetime import datetime
from functools import wraps

import joblib
import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file, redirect, url_for, session
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash
from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import career_model as ml
from career_model import INTERESTS, predict_careers, generate_tips, salary_min

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
CORS(app)

USER_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "career_users.db")


def get_db():
    connection = sqlite3.connect(USER_DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_user_db():
    with get_db() as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "error": "Please sign in to continue."}), 401
            return redirect(url_for("auth", mode="login"))
        return view(*args, **kwargs)
    return wrapped


init_user_db()


# Career Database
# mu = typical marks of that career, keywords = skills (ML training er jonno)

@app.route("/")
def home():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/auth")
def auth():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    mode = request.args.get("mode", "login")
    return render_template("auth.html", mode=mode if mode in {"login", "register"} else "login")


@app.route("/dashboard")
@login_required
def dashboard():
    with get_db() as connection:
        rows = connection.execute(
            "SELECT id, payload_json, created_at FROM reports WHERE user_id = ? ORDER BY id DESC LIMIT 5",
            (session["user_id"],)
        ).fetchall()
        total = connection.execute(
            "SELECT COUNT(*) FROM reports WHERE user_id = ?", (session["user_id"],)
        ).fetchone()[0]
    reports = []
    for row in rows:
        report = json.loads(row["payload_json"])
        reports.append({"id": row["id"], "created_at": row["created_at"], "report": report})
    return render_template("dashboard.html", reports=reports, total_reports=total,
                           user_name=session.get("user_name", "Student"))


@app.route("/assessment")
@login_required
def assessment():
    return render_template("assessment.html", user_name=session.get("user_name", "Student"))


@app.route("/results/<int:report_id>")
@login_required
def results_page(report_id):
    with get_db() as connection:
        row = connection.execute(
            "SELECT payload_json, created_at FROM reports WHERE id = ? AND user_id = ?",
            (report_id, session["user_id"])
        ).fetchone()
    if row is None:
        return redirect(url_for("dashboard"))
    report = json.loads(row["payload_json"])
    report["savedAt"] = row["created_at"]
    return render_template("results.html", report=report, user_name=session.get("user_name", "Student"))


@app.route("/api/reports/<int:report_id>")
@login_required
def get_report(report_id):
    with get_db() as connection:
        row = connection.execute(
            "SELECT payload_json FROM reports WHERE id = ? AND user_id = ?",
            (report_id, session["user_id"])
        ).fetchone()
    if row is None:
        return jsonify({"success": False, "error": "Report not found."}), 404
    return jsonify(json.loads(row["payload_json"]))


@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    if len(name) < 2:
        return jsonify({"success": False, "error": "Please enter your name."}), 400
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        return jsonify({"success": False, "error": "Enter a valid email address."}), 400
    if len(password) < 8:
        return jsonify({"success": False, "error": "Use a password with at least 8 characters."}), 400
    try:
        with get_db() as connection:
            cursor = connection.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (name, email, generate_password_hash(password), datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            )
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "An account with this email already exists."}), 409
    session.clear()
    session["user_id"] = user_id
    session["user_name"] = name
    return jsonify({"success": True, "redirect": url_for("dashboard")})


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))
    with get_db() as connection:
        user = connection.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify({"success": False, "error": "Email or password is incorrect."}), 401
    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return jsonify({"success": True, "redirect": url_for("dashboard")})


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True, "redirect": url_for("home")})


@app.route("/api/career-report", methods=["POST"])
@login_required
def career_report():
    try:
        data = request.get_json(force=True)
        name = session.get("user_name", data.get("name", "Student"))
        marks = float(data.get("marks", 0))
        age = int(data.get("age", 18))
        interests = [i for i in data.get("interests", []) if i in INTERESTS][:3]
        skills = data.get("skills", "") or ""

        if not 0 <= marks <= 100:
            return jsonify({"success": False, "error": "Marks must be 0-100"}), 400
        if not interests:
            return jsonify({"success": False, "error": "Select at least 1 interest"}), 400

        top_careers = predict_careers(marks, age, interests, skills)

        viz_data = {
            "matchScores": [c["adjustedMatch"] for c in top_careers],
            "salaries": [salary_min(c["salary"]) for c in top_careers],
            "careerNames": [c["name"] for c in top_careers],
            "marksBenchmark": marks,
            "interestsCount": len(interests),
        }

        report = {
            "success": True, "name": name, "marks": marks, "age": age,
            "interests": interests, "topCareers": top_careers,
            "vizData": viz_data,
            "tips": generate_tips(marks, interests, skills, top_careers),
            "model": {"accuracy": ml.bundle["accuracy"], "top3": ml.bundle["top3"]},
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        with get_db() as connection:
            cursor = connection.execute(
                "INSERT INTO reports (user_id, payload_json, created_at) VALUES (?, ?, ?)",
                (session["user_id"], json.dumps(report, ensure_ascii=False), report["timestamp"])
            )
            report["report_id"] = cursor.lastrowid
            connection.execute(
                "UPDATE reports SET payload_json = ? WHERE id = ?",
                (json.dumps(report, ensure_ascii=False), cursor.lastrowid)
            )
        return jsonify(report)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@app.route("/api/generate-pdf", methods=["POST"])
@login_required
def generate_pdf():
    try:
        data = request.get_json(force=True)
        name = data.get("name", "Student")
        careers = data.get("careers", [])
        tips = data.get("tips", [])

        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4)
        styles = getSampleStyleSheet()
        story = []

        title_style = ParagraphStyle("CustomTitle", parent=styles["Title"], fontSize=22,
                                     spaceAfter=20, textColor=HexColor("#0077b6"), alignment=1)
        story.append(Paragraph(f"<b>AI Career Guidance Report</b><br/><br/>Hello, <b>{name}</b>!", title_style))
        story.append(Spacer(1, 15))

        rows = [["Rank", "Career", "Match %", "AI Conf.", "Salary", "Entrance"]]
        for i, c in enumerate(careers[:5], 1):
            rows.append([str(i), c["name"], f"{c['adjustedMatch']}%",
                         f"{c['confidence']}%", c["salary"], c["entrance"]])

        table = Table(rows)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#0077b6")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("BACKGROUND", (0, 1), (-1, -1), colors.beige),
            ("GRID", (0, 0), (-1, -1), 1, colors.black),
        ]))
        story.append(table)
        story.append(Spacer(1, 20))

        story.append(Paragraph("<b>Tips</b>", styles["Heading2"]))
        for t in tips:
            # emoji PDF font e support kore na, tai bad dichhi
            clean = re.sub(r"[^\x00-\x7F₹]+", "", str(t)).replace("₹", "Rs.")
            story.append(Paragraph("- " + clean.strip(), styles["Normal"]))
            story.append(Spacer(1, 4))

        doc.build(story)
        buffer.seek(0)
        return send_file(buffer, as_attachment=True, mimetype="application/pdf",
                         download_name=f"Career_Report_{name}_{datetime.now():%Y%m%d}.pdf")
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400


@app.route("/api/retrain", methods=["POST"])
def retrain():
    
    ml.bundle = ml.train_model()
    ml.model = ml.bundle["model"]
    return jsonify({"success": True, "accuracy": ml.bundle["accuracy"], "top3": ml.bundle["top3"]})


@app.route("/api/health")
def health():
    return jsonify({"status": "AI Career ML API Running", "version": "3.0-ML",
                    "accuracy": ml.bundle["accuracy"]})


if __name__ == "__main__":
    app.run(debug=True, use_reloader=False, port=5000)
