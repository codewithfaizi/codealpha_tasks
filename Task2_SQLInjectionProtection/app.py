import re
import sqlite3
import time
from functools import wraps

from flask import Flask, request, jsonify, g

import db
import security
from ui_page import PAGE

app = Flask(__name__)

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,30}$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9 -]{10,16}$")

failed_logins = {}
MAX_FAILS = 5
LOCK_SECONDS = 300


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(data, key):
    value = data.get(key, "")
    return value if isinstance(value, str) else ""


def blocked_by_layer1(fields):
    for name, value in fields:
        if security.looks_like_injection(value):
            security.log_attack("layer1-input-filter", name, value, request.remote_addr)
            return jsonify({
                "error": "suspicious input rejected",
                "field": name,
                "blocked_by": "layer 1 (input filter)",
            }), 400
    return None


def need(scope):
    def wrap(fn):
        @wraps(fn)
        def inner(*args, **kwargs):
            cap = security.read_capability(request.headers.get("X-Capability", ""))
            if not cap or scope not in cap["scopes"]:
                security.log_attack("layer2-capability", scope, "no valid capability code", request.remote_addr)
                return jsonify({
                    "error": "valid capability code required",
                    "blocked_by": "layer 2 (capability check)",
                }), 401
            g.cap = cap
            return fn(*args, **kwargs)
        return inner
    return wrap


@app.route("/")
def home():
    return jsonify({
        "service": "SQL Injection Protection - secure data system",
        "open": "/ui",
    })


@app.route("/ui")
def ui():
    return PAGE


@app.route("/register", methods=["POST"])
def register():
    data = body()
    username = text(data, "username")
    password = text(data, "password")
    email = text(data, "email")
    phone = text(data, "phone")

    stop = blocked_by_layer1([("username", username), ("email", email), ("phone", phone)])
    if stop:
        return stop

    if not USERNAME_RE.match(username):
        return jsonify({"error": "username must be 3-30 letters, numbers or underscore"}), 400
    if len(password) < 8 or len(password) > 100:
        return jsonify({"error": "password must be 8 to 100 characters"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "invalid email"}), 400
    if not PHONE_RE.match(phone):
        return jsonify({"error": "invalid phone number"}), 400

    try:
        db.run("add_user", (
            username,
            security.encrypt(security.hash_password(password)),
            security.encrypt(email),
            security.encrypt(phone),
        ))
    except sqlite3.IntegrityError:
        return jsonify({"error": "username already taken"}), 409

    return jsonify({"message": "account created"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = body()
    username = text(data, "username")
    password = text(data, "password")
    who = (request.remote_addr, username.lower())

    stop = blocked_by_layer1([("username", username)])
    if stop:
        return stop

    now = time.time()
    recent = [t for t in failed_logins.get(who, []) if now - t < LOCK_SECONDS]
    failed_logins[who] = recent
    if len(recent) >= MAX_FAILS:
        return jsonify({"error": "too many failed attempts, try again in a few minutes"}), 429

    note = None
    if security.looks_like_injection(password):
        security.log_attack("layer2-parameterized-query", "password", "pattern found, value hidden", request.remote_addr)
        note = "injection text in password was treated as a plain string (layer 2)"

    ok = False
    rows = db.run("find_user", (username,))
    if rows:
        stored = security.decrypt(rows[0]["password_enc"])
        ok = security.check_password(password, stored)

    if not ok:
        failed_logins[who].append(now)
        out = {"error": "wrong username or password"}
        if note:
            out["note"] = note
        return jsonify(out), 401

    failed_logins.pop(who, None)
    code = security.new_capability(rows[0]["id"])
    return jsonify({"capability": code, "expires_in": security.CAP_LIFETIME})


@app.route("/logout", methods=["POST"])
@need("profile:read")
def logout():
    security.drop_capability(g.cap["code"])
    return jsonify({"message": "capability code revoked"})


@app.route("/profile")
@need("profile:read")
def profile():
    row = db.run("get_profile", (), g.cap)[0]
    return jsonify({
        "username": row["username"],
        "email": security.decrypt(row["email_enc"]),
        "phone": security.decrypt(row["phone_enc"]),
        "created_at": row["created_at"],
    })


@app.route("/vault", methods=["POST"])
@need("vault:write")
def vault_add():
    data = body()
    title = text(data, "title").strip()
    secret = text(data, "secret")
    if not title or len(title) > 100 or not secret or len(secret) > 2000:
        return jsonify({"error": "title (max 100) and secret (max 2000) are required"}), 400
    db.run("add_note", (security.encrypt(title), security.encrypt(secret)), g.cap)
    return jsonify({"message": "saved encrypted"}), 201


@app.route("/vault")
@need("vault:read")
def vault_list():
    rows = db.run("get_notes", (), g.cap)
    return jsonify([{
        "id": r["id"],
        "title": security.decrypt(r["title_enc"]),
        "secret": security.decrypt(r["body_enc"]),
        "created_at": r["created_at"],
    } for r in rows])


@app.route("/vault/raw")
@need("vault:read")
def vault_raw():
    rows = db.run("get_notes", (), g.cap)
    return jsonify([{"id": r["id"], "title_enc": r["title_enc"], "body_enc": r["body_enc"]} for r in rows])


@app.route("/security-log")
@need("profile:read")
def security_log():
    return jsonify(db.run("get_log", (), g.cap))


@app.route("/security-stats")
def security_stats():
    layers = {r["layer"]: r["total"] for r in db.run("count_by_layer")}
    return jsonify({
        "users": db.run("count_users")[0]["total"],
        "attacks_blocked": sum(layers.values()),
        "by_layer": layers,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
