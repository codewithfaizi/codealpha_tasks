import os
import sys
import tempfile
from datetime import date, timedelta

folder = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(folder, "test.db")
os.environ["BUSPASS_SECRET_FILE"] = os.path.join(folder, "test.key")
os.environ["BUSPASS_STAFF_PASSWORD"] = "StaffPass123"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import app as busapp
import db

c = busapp.app.test_client()


def signup(name, email):
    c.post("/register", json={"name": name, "email": email, "password": "Passenger123"})
    r = c.post("/login", json={"email": email, "password": "Passenger123"})
    return {"Authorization": "Bearer " + r.json["token"]}


def trip(**extra):
    stops = c.get("/routes").json[0]["stops"]
    data = {"route_id": 1, "from_stop_id": stops[0]["id"], "to_stop_id": stops[-1]["id"],
            "pass_type": "single", "rider_type": "adult"}
    data.update(extra)
    return data


def test_all():
    assert c.get("/health").json["status"] == "ok"
    assert len(c.get("/routes").json) == 3

    # pricing: 28 km -> 20 + 5*28 = 160 single, student 25% off
    q = c.get("/quote", query_string=trip()).json
    assert q["price"] == 160
    q = c.get("/quote", query_string=trip(rider_type="student")).json
    assert q["price"] == 120
    q = c.get("/quote", query_string=trip(pass_type="week", rider_type="senior")).json
    assert q["price"] == 160 * 12 // 2
    assert c.get("/quote", query_string=trip(pass_type="free")).status_code == 400
    old_day = (date.today() - timedelta(days=3)).isoformat()
    assert c.get("/quote", query_string=trip(travel_date=old_day)).status_code == 400

    ali = signup("Ali Khan", "ali@gmail.com")
    sara = signup("Sara Malik", "sara@gmail.com")
    assert c.post("/register", json={"name": "Ali", "email": "ali@gmail.com", "password": "Passenger123"}).status_code == 409
    assert c.post("/login", json={"email": "ali@gmail.com", "password": "wrong-one"}).status_code == 401
    assert c.post("/tickets", json=trip(idempotency_key="abcdefgh1")).status_code == 401

    # wrong price from the client is refused, client price is never used
    r = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-wrong-1", expected_price=10))
    assert r.status_code == 409 and r.json["server_price"] == 160
    r = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-wrong-2", price=1))
    assert r.status_code == 201 and r.json["ticket"]["price"] == 160

    # double click / retry gives the same ticket
    first = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-ali-001", expected_price=160))
    again = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-ali-001", expected_price=160))
    assert first.status_code == 201 and again.status_code == 200
    assert first.json["ticket"]["code"] == again.json["ticket"]["code"]
    assert len(c.get("/tickets", headers=ali).json) == 2

    code = first.json["ticket"]["code"]
    payload = first.json["ticket"]["qr_payload"]
    assert c.get("/tickets/" + code, headers=sara).status_code == 404
    assert c.get("/tickets/" + code + "/qr", headers=ali).data.startswith(b"<svg")

    # staff checks
    staff = {"Authorization": "Bearer " + c.post("/login", json={"email": "staff@buspass.local", "password": "StaffPass123"}).json["token"]}
    assert c.post("/verify", headers=ali, json={"payload": payload}).status_code == 403
    r = c.post("/verify", headers=staff, json={"payload": payload})
    assert r.json["result"] == "valid" and r.json["passenger"] == "Ali Khan"
    assert c.post("/verify", headers=staff, json={"payload": payload}).json["result"] == "already_used"
    assert c.post("/verify", headers=staff, json={"payload": code + ".0000000000000000"}).json["result"] == "invalid_signature"
    assert c.post("/verify", headers=staff, json={"payload": "BP-NOTREAL.abc"}).json["result"] == "unknown_ticket"

    # someone edits the price in the database -> signature no longer matches
    r = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-ali-002"))
    p2 = r.json["ticket"]["qr_payload"]
    db.run("UPDATE tickets SET price = 1 WHERE code = :c", c=r.json["ticket"]["code"])
    assert c.post("/verify", headers=staff, json={"payload": p2}).json["result"] == "invalid_signature"

    # week pass: second scan right away is flagged
    r = c.post("/tickets", headers=sara, json=trip(idempotency_key="key-sara-01", pass_type="week"))
    p3 = r.json["ticket"]["qr_payload"]
    assert c.post("/verify", headers=staff, json={"payload": p3}).json["result"] == "valid"
    assert c.post("/verify", headers=staff, json={"payload": p3}).json["result"] == "scanned_recently"

    # lost phone: old ticket dies, new one works
    r = c.post("/tickets", headers=sara, json=trip(idempotency_key="key-sara-02", pass_type="month"))
    old_code, old_payload = r.json["ticket"]["code"], r.json["ticket"]["qr_payload"]
    new = c.post("/tickets/" + old_code + "/replace", headers=sara).json["ticket"]
    assert new["code"] != old_code and new["price"] == r.json["ticket"]["price"]
    assert c.post("/verify", headers=staff, json={"payload": old_payload}).json["result"] == "ticket_replaced"
    assert c.post("/verify", headers=staff, json={"payload": new["qr_payload"]}).json["result"] == "valid"
    assert c.post("/tickets/" + old_code + "/replace", headers=sara).status_code == 409

    # cancel only for future dates
    future = (date.today() + timedelta(days=5)).isoformat()
    r = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-ali-003", travel_date=future))
    fut_code, fut_payload = r.json["ticket"]["code"], r.json["ticket"]["qr_payload"]
    assert c.post("/verify", headers=staff, json={"payload": fut_payload}).json["result"] == "not_valid_yet"
    assert c.post("/tickets/" + fut_code + "/cancel", headers=ali).status_code == 200
    assert c.post("/verify", headers=staff, json={"payload": fut_payload}).json["result"] == "ticket_cancelled"
    todays = c.post("/tickets", headers=ali, json=trip(idempotency_key="key-ali-004")).json["ticket"]["code"]
    assert c.post("/tickets/" + todays + "/cancel", headers=ali).status_code == 409

    stats = c.get("/admin/stats", headers=staff).json
    assert stats["revenue_pkr"] > 0 and stats["scans"]["valid"] >= 3

    for _ in range(5):
        c.post("/login", json={"email": "sara@gmail.com", "password": "nope-nope"})
    assert c.post("/login", json={"email": "sara@gmail.com", "password": "Passenger123"}).status_code == 429
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    test_all()
