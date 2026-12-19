import hashlib
import hmac
import os
import secrets

SECRET_FILE = os.environ.get("TICKET_SECRET_FILE", "ticket.secret")


def load_secret():
    from_env = os.environ.get("TICKET_SECRET")
    if from_env:
        return from_env.encode()
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "rb") as f:
            return f.read()
    secret = secrets.token_hex(32).encode()
    with open(SECRET_FILE, "wb") as f:
        f.write(secret)
    return secret


SECRET = load_secret()


def make_ref():
    return "BP-" + secrets.token_hex(4).upper()


def sign(ref, trip_id, seat_no, name, price):
    message = f"{ref}|{trip_id}|{seat_no}|{name}|{price}".encode()
    return hmac.new(SECRET, message, hashlib.sha256).hexdigest()[:20]


def make_code(ref, trip_id, seat_no, name, price):
    return ref + "." + sign(ref, trip_id, seat_no, name, price)


def code_matches(code, row):
    # row comes from the database, so if someone edited the price or name there, this fails
    expected = make_code(row["ref"], row["trip_id"], row["seat_no"], row["passenger_name"], row["price"])
    return hmac.compare_digest(code, expected)
