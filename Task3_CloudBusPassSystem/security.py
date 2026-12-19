import base64
import hashlib
import hmac
import json
import os
import secrets
import time

SECRET_FILE = os.environ.get("BUSPASS_SECRET_FILE", "secret.key")


def load_secret():
    from_env = os.environ.get("TICKET_SECRET")
    if from_env:
        return from_env.encode()
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "rb") as f:
            return f.read().strip()
    value = secrets.token_hex(32).encode()
    with open(SECRET_FILE, "wb") as f:
        f.write(value)
    return value


SECRET = load_secret()


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return base64.b64encode(salt + digest).decode()


def check_password(password, stored):
    raw = base64.b64decode(stored)
    salt, digest = raw[:16], raw[16:]
    test = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(test, digest)


DUMMY_HASH = hash_password("not-a-real-password")


# login tokens are signed, not stored, so any server behind the load balancer can check them
def make_token(user_id, role, hours=8):
    payload = {"uid": user_id, "role": role, "exp": int(time.time()) + hours * 3600}
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()
    return body + "." + sig


def read_token(token):
    try:
        body, sig = token.split(".")
        good = hmac.new(SECRET, body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return None
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if payload["exp"] < time.time():
            return None
        return payload
    except Exception:
        return None


def new_ticket_code():
    return "BP-" + secrets.token_hex(5).upper()


# the signature covers everything that matters, so changing price or dates breaks it
SIGNED_FIELDS = ["code", "user_id", "route_id", "from_stop_id", "to_stop_id",
                 "pass_type", "rider_type", "price", "valid_from", "valid_until"]


def ticket_signature(ticket):
    message = "|".join(str(ticket[k]) for k in SIGNED_FIELDS)
    return hmac.new(SECRET, message.encode(), hashlib.sha256).hexdigest()
