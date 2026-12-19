import os

from sqlalchemy import (Column, ForeignKey, Integer, MetaData, String, Table,
                        UniqueConstraint, create_engine, event, text)
from sqlalchemy.exc import IntegrityError

import security

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///buspass.db")
is_sqlite = DATABASE_URL.startswith("sqlite")

if is_sqlite:
    engine = create_engine(DATABASE_URL, connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def sqlite_settings(conn, record):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=10, max_overflow=20)

meta = MetaData()

users = Table(
    "users", meta,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False),
    Column("email", String(150), nullable=False, unique=True),
    Column("password_hash", String(300), nullable=False),
    Column("role", String(20), nullable=False),
    Column("created_at", String(40)),
)

routes = Table(
    "routes", meta,
    Column("id", Integer, primary_key=True),
    Column("name", String(100), nullable=False),
    Column("description", String(200)),
)

stops = Table(
    "stops", meta,
    Column("id", Integer, primary_key=True),
    Column("route_id", Integer, ForeignKey("routes.id"), nullable=False),
    Column("name", String(100), nullable=False),
    Column("position", Integer, nullable=False),
    Column("km", Integer, nullable=False),
)

tickets = Table(
    "tickets", meta,
    Column("id", Integer, primary_key=True),
    Column("code", String(30), nullable=False, unique=True),
    Column("signature", String(64), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id"), nullable=False),
    Column("route_id", Integer, nullable=False),
    Column("from_stop_id", Integer, nullable=False),
    Column("to_stop_id", Integer, nullable=False),
    Column("pass_type", String(20), nullable=False),
    Column("rider_type", String(20), nullable=False),
    Column("price", Integer, nullable=False),
    Column("travel_date", String(10), nullable=False),
    Column("valid_from", String(10), nullable=False),
    Column("valid_until", String(10), nullable=False),
    Column("status", String(20), nullable=False),
    Column("idempotency_key", String(64), nullable=False),
    Column("replaced_by", String(30)),
    Column("created_at", String(40)),
    Column("used_at", String(40)),
    UniqueConstraint("user_id", "idempotency_key", name="one_booking_per_key"),
)

scans = Table(
    "scans", meta,
    Column("id", Integer, primary_key=True),
    Column("ticket_id", Integer),
    Column("staff_id", Integer),
    Column("result", String(30)),
    Column("scanned_at", String(40)),
)


def rows(sql, **params):
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(sql), params)]


def one(sql, **params):
    found = rows(sql, **params)
    return found[0] if found else None


def run(sql, **params):
    with engine.begin() as conn:
        return conn.execute(text(sql), params).rowcount


def run_all(steps):
    # several statements in one transaction, all or nothing
    with engine.begin() as conn:
        for sql, params in steps:
            conn.execute(text(sql), params)


SAMPLE_ROUTES = [
    ("R1 Central Line", "Shahdara to Johar Town", [
        ("Shahdara", 0), ("Data Darbar", 6), ("Anarkali", 9), ("Mall Road", 11),
        ("Gulberg", 15), ("Model Town", 21), ("Johar Town", 28)]),
    ("R2 Airport Express", "Railway Station to Airport", [
        ("Railway Station", 0), ("Liberty Market", 7), ("DHA Phase 5", 15), ("Airport", 24)]),
    ("R3 Canal Road", "Thokar to Wahdat Road", [
        ("Thokar Niaz Baig", 0), ("Canal Park", 5), ("Jail Road", 10),
        ("Mozang", 14), ("Wahdat Road", 18)]),
]


def setup():
    meta.create_all(engine)
    try:
        if one("SELECT COUNT(*) AS n FROM routes")["n"] == 0:
            for name, desc, stop_list in SAMPLE_ROUTES:
                run("INSERT INTO routes (name, description) VALUES (:n, :d)", n=name, d=desc)
                route_id = one("SELECT id FROM routes WHERE name = :n", n=name)["id"]
                for pos, (stop_name, km) in enumerate(stop_list):
                    run("INSERT INTO stops (route_id, name, position, km) VALUES (:r, :n, :p, :k)",
                        r=route_id, n=stop_name, p=pos, k=km)
        if not one("SELECT id FROM users WHERE role = 'staff'"):
            password = os.environ.get("BUSPASS_STAFF_PASSWORD", "Staff@12345")
            run("INSERT INTO users (name, email, password_hash, role, created_at) "
                "VALUES ('Conductor', 'staff@buspass.local', :p, 'staff', '')",
                p=security.hash_password(password))
    except IntegrityError:
        pass  # another server started at the same time and already added them
