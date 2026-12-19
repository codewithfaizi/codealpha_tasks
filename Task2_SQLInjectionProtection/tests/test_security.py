import os
import sqlite3
import sys
import tempfile
import time

folder = tempfile.mkdtemp()
os.environ["TASK2_DB"] = os.path.join(folder, "test.db")
os.environ["TASK2_KEY_FILE"] = os.path.join(folder, "test.key")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app import app
import db

c = app.test_client()


def make_user(name, mail="ali@gmail.com", phone="0300-1234567"):
    return c.post("/register", json={"username": name, "password": "StrongPass1", "email": mail, "phone": phone})


def login(name, pw="StrongPass1"):
    return c.post("/login", json={"username": name, "password": pw})


def test_all():
    assert make_user("ali").status_code == 201
    assert make_user("ali").status_code == 409

    raw = sqlite3.connect(db.DB_FILE).execute("SELECT email_enc, phone_enc, password_enc FROM users").fetchone()
    assert "ali@gmail.com" not in raw[0] and "0300" not in raw[1] and "StrongPass1" not in raw[2]

    assert login("ali", "wrongpass").status_code == 401
    r = login("ali")
    assert r.status_code == 200
    head = {"X-Capability": r.json["capability"]}

    r = c.post("/login", json={"username": "admin' OR '1'='1' --", "password": "x"})
    assert r.status_code == 400 and "layer 1" in r.json["blocked_by"]

    r = c.post("/login", json={"username": "ali", "password": "' OR '1'='1"})
    assert r.status_code == 401 and "capability" not in r.json

    r = c.post("/register", json={"username": "x'; DROP TABLE users; --", "password": "12345678", "email": "a@b.com", "phone": "03001234567"})
    assert r.status_code == 400
    assert c.post("/register", json={"username": "u2", "password": "12345678", "email": "bad", "phone": "03001234567"}).status_code == 400

    r = c.get("/vault")
    assert r.status_code == 401 and "layer 2" in r.json["blocked_by"]
    assert c.get("/vault", headers={"X-Capability": "fake-code"}).status_code == 401

    assert c.post("/vault", json={"title": "bank", "secret": "pin 4455"}, headers=head).status_code == 201
    notes = c.get("/vault", headers=head).json
    assert notes[0]["secret"] == "pin 4455"
    stored = c.get("/vault/raw", headers=head).json
    assert "pin 4455" not in stored[0]["body_enc"] and "bank" not in stored[0]["title_enc"]
    assert c.get("/profile", headers=head).json["email"] == "ali@gmail.com"

    make_user("sara", "sara@gmail.com", "03211234567")
    h2 = {"X-Capability": login("sara").json["capability"]}
    assert c.get("/vault", headers=h2).json == []

    sqlite3.connect(db.DB_FILE).execute("UPDATE capabilities SET expires_at = ?", (int(time.time()) - 5,)).connection.commit()
    assert c.get("/vault", headers=head).status_code == 401

    for _ in range(5):
        login("sara", "badbadbad")
    assert login("sara").status_code == 429

    stats = c.get("/security-stats").json
    assert stats["attacks_blocked"] >= 4
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    test_all()
