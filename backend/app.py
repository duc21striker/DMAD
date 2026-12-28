import hashlib
import os
import re
import time
from collections import defaultdict, deque
from pathlib import Path
from functools import wraps

from flask import Flask, jsonify, request, send_from_directory, render_template, session, redirect, url_for
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix

import db

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "docs"
TEMPLATES = Path(__file__).resolve().parent / "templates"

app = Flask(__name__, static_folder=None, template_folder=str(TEMPLATES))
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "3d96aceff959e249a71c52522e9da0c1")
CORS(app, resources={r"/api/*": {"origins": [
    "https://duc21striker.github.io",
]}})
# Render appends the visitor address at the trusted right-hand end of X-Forwarded-For.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)
db.init_db()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
INTERESTS = {"Branding", "Website", "Media", "Not sure yet"}
SALT = os.environ.get("DMAD_SALT", "dmad-local-salt")

RATE_LIMIT = 5
RATE_WINDOW = 10 * 60
_hits = defaultdict(deque)

ADMIN_USERNAME = os.environ.get("ADMIN_USER", "dmad-admin")
ADMIN_PASS_HASH = generate_password_hash(os.environ.get("ADMIN_PASS", "proof-first-2026"))

def too_many(ip):
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return True
    q.append(now)
    return False

def clean(value, limit, preserve_newlines=False):
    raw = str(value or "").strip()
    if preserve_newlines:
        raw = "\n".join(" ".join(line.split()) for line in raw.splitlines())
    else:
        raw = " ".join(raw.split())
    return raw[:limit]

def validate(payload):
    data = {
        "name": clean(payload.get("name"), 100),
        "email": clean(payload.get("email"), 160).lower(),
        "phone": clean(payload.get("phone"), 30),
        "business": clean(payload.get("business"), 120),
        "interest": clean(payload.get("interest"), 30),
        "message": clean(payload.get("message"), 2000, preserve_newlines=True),
    }
    if data["interest"] not in INTERESTS:
        data["interest"] = ""
    
    errors = {}
    if len(data["name"]) < 2:
        errors["name"] = "Please enter your name."
    if not EMAIL_RE.match(data["email"]):
        errors["email"] = "Please enter a valid email address."
    if len(data["message"]) < 10:
        errors["message"] = "Please tell us a little more (at least 10 characters)."
    return data, errors

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated_function

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        user = request.form.get("username")
        password = request.form.get("password")
        if user == ADMIN_USERNAME and check_password_hash(ADMIN_PASS_HASH, password):
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        return render_template("login.html", error="Invalid username or password.")
    return render_template("login.html")

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))

@app.route("/admin")
@login_required
def admin_dashboard():
    enquiries = db.list_enquiries()
    return render_template("dashboard.html", enquiries=enquiries)

@app.post("/api/admin/status/<int:enquiry_id>")
@login_required
def update_status(enquiry_id):
    data = request.get_json(silent=True) or {}
    new_status = data.get("status", "contacted")
    if new_status not in {"new", "contacted", "archived"}:
        return jsonify(ok=False, message="Invalid status"), 400
    db.update_enquiry_status(enquiry_id, new_status)
    return jsonify(ok=True)

@app.post("/api/contact")
def contact():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        payload = request.form.to_dict()

    if payload.get("_gotcha"):
        return jsonify(ok=True, message="Message received. We will reply within 24 hours."), 200

    request_id = payload.get("request_id")
    if request_id is not None and (
        not isinstance(request_id, str)
        or not re.fullmatch(r"[A-Za-z0-9._:-]{1,64}", request_id)
    ):
        return jsonify(ok=False, message="Invalid request identifier."), 400

    data, errors = validate(payload)
    if errors:
        return jsonify(ok=False, errors=errors, message="Please check the highlighted fields."), 400

    success = {"ok": True, "message": "Message received. We will reply within 24 hours."}
    if request_id and db.get_recent_request(request_id) is not None:
        return jsonify(**success), 201

    ip = request.remote_addr or "unknown"
    if too_many(ip):
        return jsonify(ok=False, message="Too many messages. Please try again in a few minutes, or use WhatsApp."), 429

    ip_hash = hashlib.sha256((SALT + ip).encode()).hexdigest()[:16]
    db.add_enquiry(data, ip_hash, request.headers.get("User-Agent", ""), request_id=request_id)
    return jsonify(**success), 201

@app.get("/api/health")
def health():
    return {"status": "ok", "site": "DMAD"}

@app.get("/")
def home():
    return send_from_directory(FRONTEND, "index.html")

@app.get("/<path:filename>")
def assets(filename):
    return send_from_directory(FRONTEND, filename)

if __name__ == "__main__":
    db.init_db()
    app.run(debug=True, port=5000)
