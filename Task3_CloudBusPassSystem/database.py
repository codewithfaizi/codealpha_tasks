import os
from datetime import datetime, timedelta

from sqlalchemy import (create_engine, event, MetaData, Table, Column, Integer, String,
                        ForeignKey, UniqueConstraint, insert, select, func)
from sqlalchemy.exc import IntegrityError

DB_URL = os.environ.get("DATABASE_URL", "sqlite:///bus.db")
if DB_URL.startswith("postgres://"):
    DB_URL = DB_URL.replace("postgres://", "postgresql://", 1)
USING_SQLITE = DB_URL.startswith("sqlite")

TIME_FMT = "%Y-%m-%d %H:%M:%S"


def make_engine(immediate):
    if not USING_SQLITE:
        return create_engine(DB_URL, pool_pre_ping=True, pool_size=5, max_overflow=10)

    eng = create_engine(DB_URL, connect_args={"timeout": 30})

    @event.listens_for(eng, "connect")
    def on_connect(dbapi_conn, record):
        dbapi_conn.isolation_level = None
        dbapi_conn.execute("PRAGMA journal_mode=WAL")

    if immediate:
        # writers take the lock first, so two people can't grab the same seat
        @event.listens_for(eng, "begin")
        def on_begin(conn):
            conn.exec_driver_sql("BEGIN IMMEDIATE")

    return eng


read_engine = make_engine(False)
write_engine = make_engine(True) if USING_SQLITE else read_engine

meta = MetaData()

routes = Table(
    "routes", meta,
    Column("id", Integer, primary_key=True),
    Column("origin", String(50), nullable=False),
    Column("destination", String(50), nullable=False),
    Column("distance_km", Integer, nullable=False),
    Column("base_fare", Integer, nullable=False),
)

trips = Table(
    "trips", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("route_id", Integer, ForeignKey("routes.id"), nullable=False),
    Column("depart_at", String(19), nullable=False),
    Column("total_seats", Integer, nullable=False, default=40),
    Column("status", String(12), nullable=False, default="open"),
    UniqueConstraint("route_id", "depart_at", name="one_trip_per_time"),
)

tickets = Table(
    "tickets", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("ref", String(20), nullable=False, unique=True),
    Column("group_key", String(64), index=True),
    Column("trip_id", Integer, ForeignKey("trips.id"), nullable=False),
    Column("seat_no", Integer, nullable=False),
    Column("passenger_name", String(80), nullable=False),
    Column("phone", String(20), nullable=False, index=True),
    Column("category", String(10), nullable=False),
    Column("price", Integer, nullable=False),
    Column("status", String(12), nullable=False),
    Column("code", String(60), nullable=False),
    Column("created_at", String(19), nullable=False),
    Column("used_at", String(19)),
    Column("cancelled_at", String(19)),
    Column("refund", Integer),
)

# one row per taken seat. the primary key is what stops double booking
seat_holds = Table(
    "seat_holds", meta,
    Column("trip_id", Integer, ForeignKey("trips.id"), primary_key=True),
    Column("seat_no", Integer, primary_key=True),
    Column("ticket_ref", String(20), nullable=False),
)

audit_log = Table(
    "audit_log", meta,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("at", String(19), nullable=False),
    Column("action", String(30), nullable=False),
    Column("ref", String(20)),
    Column("detail", String(200)),
)

ROUTES = [
    (1, "Lahore", "Islamabad", 380, 1800),
    (2, "Lahore", "Faisalabad", 180, 900),
    (3, "Karachi", "Hyderabad", 160, 700),
    (4, "Lahore", "Multan", 340, 1500),
]
DEPARTURE_TIMES = ["07:00", "10:00", "14:00", "18:00"]


def now_str():
    return datetime.now().strftime(TIME_FMT)


def ensure_trips(days=4):
    today = datetime.now().date()
    for r in ROUTES:
        for d in range(days):
            for t in DEPARTURE_TIMES:
                depart = datetime.strptime(f"{today + timedelta(days=d)} {t}:00", TIME_FMT)
                if depart <= datetime.now():
                    continue
                try:
                    with write_engine.begin() as conn:
                        conn.execute(insert(trips).values(
                            route_id=r[0], depart_at=depart.strftime(TIME_FMT), total_seats=40, status="open"))
                except IntegrityError:
                    pass


def init_db():
    meta.create_all(write_engine)
    for r in ROUTES:
        try:
            with write_engine.begin() as conn:
                conn.execute(insert(routes).values(
                    id=r[0], origin=r[1], destination=r[2], distance_km=r[3], base_fare=r[4]))
        except IntegrityError:
            pass
    ensure_trips()
