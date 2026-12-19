import hmac
import re
import socket
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from io import BytesIO

import segno
from flask import Flask, Response, g, jsonify, request
from sqlalchemy.exc import IntegrityError

import db
import pricing
import security
from ui_page import PAGE

app = Flask(__name__)
db.setup()

PK_TIME = timezone(timedelta(hours=5))
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

TICKET_SQL = """
SELECT t.*, r.name AS route_name, f.name AS from_name, d.name AS to_name
FROM tickets t
JOIN routes r ON r.id = t.route_id
JOIN stops f ON f.id = t.from_stop_id
JOIN stops d ON d.id = t.to_stop_id
"""

failed_logins = {}
MAX_FAILS = 5
LOCK_SECONDS = 300
SCAN_GAP = 180  # seconds, same pass scanned twice inside this time is flagged

route_cache = {"time": 0, "data": None}


def now():
    return datetime.now(PK_TIME)


def today():
    return now().date()


def body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def text(data, key):
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def login_required(role=None):
    def wrap(fn):
        @wraps(fn)
        def inner(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            token = header[7:] if header.startswith("Bearer ") else ""
            user = security.read_token(token)
            if not user:
                return jsonify({"error": "please log in"}), 401
            if role and user["role"] != role:
                return jsonify({"error": "staff only"}), 403
            g.user = user
            return fn(*args, **kwargs)
        return inner
    return wrap


def show(t):
    return {
        "code": t["code"],
        "status": t["status"],
        "route": t["route_name"],
        "from": t["from_name"],
        "to": t["to_name"],
        "pass_type": t["pass_type"],
        "rider_type": t["rider_type"],
        "price": t["price"],
        "valid_from": t["valid_from"],
        "valid_until": t["valid_until"],
        "replaced_by": t["replaced_by"],
        "qr_payload": t["code"] + "." + t["signature"][:16],
    }


def my_ticket(code):
    return db.one(TICKET_SQL + " WHERE t.code = :c AND t.user_id = :u", c=code, u=g.user["uid"])


def read_trip(data):
    try:
        route_id = int(data.get("route_id"))
        from_id = int(data.get("from_stop_id"))
        to_id = int(data.get("to_stop_id"))
    except (TypeError, ValueError):
        return None, "route_id, from_stop_id and to_stop_id must be numbers"

    pass_type = data.get("pass_type")
    rider_type = data.get("rider_type") or "adult"
    if pass_type not in pricing.PASS_TYPES:
        return None, "pass_type must be one of: " + ", ".join(pricing.PASS_TYPES)
    if rider_type not in pricing.RIDER_DISCOUNT:
        return None, "rider_type must be one of: " + ", ".join(pricing.RIDER_DISCOUNT)
    if from_id == to_id:
        return None, "pick two different stops"

    a = db.one("SELECT * FROM stops WHERE id = :i AND route_id = :r", i=from_id, r=route_id)
    b = db.one("SELECT * FROM stops WHERE id = :i AND route_id = :r", i=to_id, r=route_id)
    if not a or not b:
        return None, "those stops are not on this route"

    try:
        travel = date.fromisoformat(str(data.get("travel_date") or today().isoformat()))
    except ValueError:
        return None, "travel_date must look like 2026-12-25"
    if travel < today() or travel > today() + timedelta(days=30):
        return None, "travel_date must be within the next 30 days"

    info = pricing.work_out_price(abs(a["km"] - b["km"]), pass_type, rider_type)
    last_day = travel + timedelta(days=pricing.PASS_TYPES[pass_type]["days"] - 1)
    trip = {
        "route_id": route_id, "from_stop_id": from_id, "to_stop_id": to_id,
        "pass_type": pass_type, "rider_type": rider_type,
        "travel_date": travel.isoformat(), "valid_until": last_day.isoformat(),
        "pricing": info,
    }
    return trip, None


@app.route("/")
def home():
    return jsonify({"service": "Cloud Bus Pass System", "open": "/ui"})


@app.route("/ui")
def ui():
    return PAGE


@app.route("/health")
def health():
    try:
        db.one("SELECT 1 AS ok")
    except Exception:
        return jsonify({"status": "database down"}), 503
    return jsonify({"status": "ok", "server": socket.gethostname()})


@app.route("/routes")
def list_routes():
    if route_cache["data"] is None or time.time() - route_cache["time"] > 60:
        result = []
        for r in db.rows("SELECT * FROM routes ORDER BY id"):
            r["stops"] = db.rows("SELECT id, name, km FROM stops WHERE route_id = :r ORDER BY position", r=r["id"])
            result.append(r)
        route_cache["data"] = result
        route_cache["time"] = time.time()
    return jsonify(route_cache["data"])


@app.route("/quote")
def quote():
    trip, error = read_trip(request.args.to_dict())
    if error:
        return jsonify({"error": error}), 400
    return jsonify({"travel_date": trip["travel_date"], "valid_until": trip["valid_until"], **trip["pricing"]})


@app.route("/register", methods=["POST"])
def register():
    data = body()
    name, email, password = text(data, "name"), text(data, "email").lower(), data.get("password", "")
    if not 2 <= len(name) <= 60:
        return jsonify({"error": "name must be 2 to 60 characters"}), 400
    if not EMAIL_RE.match(email):
        return jsonify({"error": "invalid email"}), 400
    if not isinstance(password, str) or not 8 <= len(password) <= 100:
        return jsonify({"error": "password must be 8 to 100 characters"}), 400
    try:
        db.run("INSERT INTO users (name, email, password_hash, role, created_at) "
               "VALUES (:n, :e, :p, 'passenger', :t)",
               n=name, e=email, p=security.hash_password(password), t=now().isoformat())
    except IntegrityError:
        return jsonify({"error": "email already registered"}), 409
    return jsonify({"message": "account created"}), 201


@app.route("/login", methods=["POST"])
def login():
    data = body()
    email, password = text(data, "email").lower(), data.get("password", "")
    if not isinstance(password, str):
        password = ""

    who = (request.remote_addr, email)
    recent = [t for t in failed_logins.get(who, []) if time.time() - t < LOCK_SECONDS]
    failed_logins[who] = recent
    if len(recent) >= MAX_FAILS:
        return jsonify({"error": "too many failed attempts, try again in a few minutes"}), 429

    user = db.one("SELECT * FROM users WHERE email = :e", e=email)
    if user:
        ok = security.check_password(password, user["password_hash"])
    else:
        security.check_password(password, security.DUMMY_HASH)
        ok = False

    if not ok:
        failed_logins[who].append(time.time())
        return jsonify({"error": "wrong email or password"}), 401

    failed_logins.pop(who, None)
    return jsonify({
        "token": security.make_token(user["id"], user["role"]),
        "name": user["name"],
        "role": user["role"],
    })


@app.route("/tickets", methods=["POST"])
@login_required()
def book():
    data = body()
    key = text(data, "idempotency_key")
    if not 8 <= len(key) <= 64:
        return jsonify({"error": "idempotency_key (8 to 64 characters) is required"}), 400

    # same request sent twice (double click, retry after timeout) gives the same ticket
    old = db.one(TICKET_SQL + " WHERE t.user_id = :u AND t.idempotency_key = :k", u=g.user["uid"], k=key)
    if old:
        return jsonify({"note": "duplicate request, nothing charged twice", "ticket": show(old)}), 200

    trip, error = read_trip(data)
    if error:
        return jsonify({"error": error}), 400

    # the price always comes from the server, a different one from the client is refused
    price = trip["pricing"]["price"]
    if "expected_price" in data and data["expected_price"] != price:
        return jsonify({"error": "price does not match, please get a new quote", "server_price": price}), 409

    ticket = {
        "code": security.new_ticket_code(),
        "user_id": g.user["uid"],
        "route_id": trip["route_id"],
        "from_stop_id": trip["from_stop_id"],
        "to_stop_id": trip["to_stop_id"],
        "pass_type": trip["pass_type"],
        "rider_type": trip["rider_type"],
        "price": price,
        "valid_from": trip["travel_date"],
        "valid_until": trip["valid_until"],
    }
    try:
        db.run(
            "INSERT INTO tickets (code, signature, user_id, route_id, from_stop_id, to_stop_id, pass_type, "
            "rider_type, price, travel_date, valid_from, valid_until, status, idempotency_key, created_at) "
            "VALUES (:code, :sig, :user_id, :route_id, :from_stop_id, :to_stop_id, :pass_type, :rider_type, "
            ":price, :travel, :valid_from, :valid_until, 'active', :key, :created)",
            sig=security.ticket_signature(ticket), travel=trip["travel_date"], key=key,
            created=now().isoformat(), **ticket)
    except IntegrityError:
        old = db.one(TICKET_SQL + " WHERE t.user_id = :u AND t.idempotency_key = :k", u=g.user["uid"], k=key)
        return jsonify({"note": "duplicate request, nothing charged twice", "ticket": show(old)}), 200

    created = my_ticket(ticket["code"])
    return jsonify({"payment": "SIMULATED - paid " + str(price) + " PKR", "ticket": show(created)}), 201


@app.route("/tickets")
@login_required()
def my_tickets():
    found = db.rows(TICKET_SQL + " WHERE t.user_id = :u ORDER BY t.id DESC", u=g.user["uid"])
    return jsonify([show(t) for t in found])


@app.route("/tickets/<code>")
@login_required()
def one_ticket(code):
    t = my_ticket(code)
    if not t:
        return jsonify({"error": "ticket not found"}), 404
    return jsonify(show(t))


@app.route("/tickets/<code>/qr")
@login_required()
def ticket_qr(code):
    t = my_ticket(code)
    if not t:
        return jsonify({"error": "ticket not found"}), 404
    buffer = BytesIO()
    segno.make(code + "." + t["signature"][:16], error="m").save(buffer, kind="svg", scale=5, xmldecl=False)
    return Response(buffer.getvalue(), mimetype="image/svg+xml")


@app.route("/tickets/<code>/replace", methods=["POST"])
@login_required()
def replace_ticket(code):
    old = my_ticket(code)
    if not old:
        return jsonify({"error": "ticket not found"}), 404
    if old["status"] != "active":
        return jsonify({"error": "only an active ticket can be replaced"}), 409

    new = {k: old[k] for k in ["user_id", "route_id", "from_stop_id", "to_stop_id", "pass_type",
                                "rider_type", "price", "valid_from", "valid_until"]}
    new["code"] = security.new_ticket_code()

    # old code stops working and the new one starts, in one transaction
    db.run_all([
        ("UPDATE tickets SET status = 'replaced', replaced_by = :n WHERE code = :o",
         {"n": new["code"], "o": code}),
        ("INSERT INTO tickets (code, signature, user_id, route_id, from_stop_id, to_stop_id, pass_type, "
         "rider_type, price, travel_date, valid_from, valid_until, status, idempotency_key, created_at) "
         "VALUES (:code, :sig, :user_id, :route_id, :from_stop_id, :to_stop_id, :pass_type, :rider_type, "
         ":price, :valid_from, :valid_from, :valid_until, 'active', :key, :created)",
         {**new, "sig": security.ticket_signature(new), "key": "replace-" + code, "created": now().isoformat()}),
    ])
    return jsonify({"message": "old ticket blocked, new ticket issued", "ticket": show(my_ticket(new["code"]))}), 201


@app.route("/tickets/<code>/cancel", methods=["POST"])
@login_required()
def cancel_ticket(code):
    t = my_ticket(code)
    if not t:
        return jsonify({"error": "ticket not found"}), 404
    if t["status"] != "active" or t["valid_from"] <= today().isoformat():
        return jsonify({"error": "only an unused ticket for a future date can be cancelled"}), 409
    changed = db.run("UPDATE tickets SET status = 'cancelled' WHERE code = :c AND status = 'active'", c=code)
    if not changed:
        return jsonify({"error": "ticket changed, try again"}), 409
    return jsonify({"message": "ticket cancelled", "refund": "SIMULATED - " + str(t["price"]) + " PKR"})


@app.route("/verify", methods=["POST"])
@login_required("staff")
def verify():
    payload = text(body(), "payload")
    code, _, sig = payload.partition(".")
    t = db.one(TICKET_SQL + " WHERE t.code = :c", c=code)

    def answer(result, ok, extra=None, status=200):
        db.run("INSERT INTO scans (ticket_id, staff_id, result, scanned_at) VALUES (:t, :s, :r, :w)",
               t=t["id"] if t else None, s=g.user["uid"], r=result, w=now().isoformat())
        out = {"result": result, "ok": ok}
        out.update(extra or {})
        return jsonify(out), status

    if not t:
        return answer("unknown_ticket", False, status=404)

    # checks the QR signature and also the ticket row in the database
    real = security.ticket_signature(t)
    if not hmac.compare_digest(sig, real[:16]) or not hmac.compare_digest(t["signature"], real):
        return answer("invalid_signature", False, status=400)

    owner = db.one("SELECT name FROM users WHERE id = :i", i=t["user_id"])
    details = {
        "passenger": owner["name"], "rider_type": t["rider_type"], "pass_type": t["pass_type"],
        "route": t["route_name"], "from": t["from_name"], "to": t["to_name"],
        "valid_from": t["valid_from"], "valid_until": t["valid_until"],
    }

    if t["status"] == "used":
        return answer("already_used", False, details)
    if t["status"] != "active":
        return answer("ticket_" + t["status"], False, details)

    day = today().isoformat()
    if day < t["valid_from"]:
        return answer("not_valid_yet", False, details)
    if day > t["valid_until"]:
        return answer("expired", False, details)

    if t["pass_type"] == "single":
        # only one scan can win this update, so two conductors cannot both accept it
        changed = db.run("UPDATE tickets SET status = 'used', used_at = :w WHERE code = :c AND status = 'active'",
                         w=now().isoformat(), c=code)
        if not changed:
            return answer("already_used", False, details)
    else:
        last = db.one("SELECT scanned_at FROM scans WHERE ticket_id = :t AND result = 'valid' "
                      "ORDER BY id DESC LIMIT 1", t=t["id"])
        if last and (now() - datetime.fromisoformat(last["scanned_at"])).total_seconds() < SCAN_GAP:
            return answer("scanned_recently", False, details)

    return answer("valid", True, details)


@app.route("/admin/stats")
@login_required("staff")
def stats():
    by_status = {r["status"]: r["n"] for r in db.rows("SELECT status, COUNT(*) AS n FROM tickets GROUP BY status")}
    revenue = db.one("SELECT COALESCE(SUM(price), 0) AS total FROM tickets "
                     "WHERE status IN ('active', 'used')")["total"]
    scan_results = {r["result"]: r["n"] for r in db.rows("SELECT result, COUNT(*) AS n FROM scans GROUP BY result")}
    return jsonify({"tickets_by_status": by_status, "revenue_pkr": revenue, "scans": scan_results})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)
