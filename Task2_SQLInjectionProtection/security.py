import base64
import hashlib
import hmac
import os
import re
import secrets
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import db

KEY_FILE = os.environ.get("TASK2_KEY_FILE", "secret.key")
CAP_LIFETIME = 15 * 60

ALL_SCOPES = ["profile:read", "vault:read", "vault:write"]


def load_key():
    from_env = os.environ.get("AES_KEY")
    if from_env:
        key = base64.b64decode(from_env)
    elif os.path.exists(KEY_FILE):
        with open(KEY_FILE, "rb") as f:
            key = f.read()
    else:
        key = os.urandom(32)
        with open(KEY_FILE, "wb") as f:
            f.write(key)
    if len(key) != 32:
        raise ValueError("AES key must be exactly 32 bytes for AES-256")
    return key


aes = AESGCM(load_key())


def encrypt(text):
    nonce = os.urandom(12)
    data = aes.encrypt(nonce, text.encode("utf-8"), None)
    return base64.b64encode(nonce + data).decode()


def decrypt(token):
    raw = base64.b64decode(token)
    return aes.decrypt(raw[:12], raw[12:], None).decode("utf-8")


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return base64.b64encode(salt + digest).decode()


def check_password(password, stored):
    raw = base64.b64decode(stored)
    salt, digest = raw[:16], raw[16:]
    test = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(test, digest)


# layer 1: look for typical sql injection patterns
PATTERNS = [
    r"['\"`]",
    r"--|/\*|\*/|#",
    r";",
    r"\b(or|and)\b\s+\S+\s*(=|like|>|<)",
    r"\bunion\b\s+(all\s+)?select\b",
    r"\b(select|insert|update|delete|drop|alter|truncate|exec)\b.*\b(from|into|table|set|where)\b",
    r"\b(sleep|benchmark|waitfor)\b",
]
COMPILED = [re.compile(p, re.IGNORECASE) for p in PATTERNS]


def looks_like_injection(text):
    return any(p.search(text) for p in COMPILED)


def log_attack(layer, field, value, ip):
    db.run("add_log", (layer, field, str(value)[:80], ip or "unknown"))


# layer 2: capability codes + parameterized queries (see db.py)
def hash_code(code):
    return hashlib.sha256(code.encode()).hexdigest()


def new_capability(user_id, scopes=None):
    scopes = scopes or ALL_SCOPES
    code = secrets.token_urlsafe(32)
    now = int(time.time())
    db.run("clean_caps", (now,))
    db.run("add_cap", (hash_code(code), user_id, ",".join(scopes), now + CAP_LIFETIME))
    return code


def read_capability(code):
    if not code or len(code) > 100:
        return None
    rows = db.run("find_cap", (hash_code(code),))
    if not rows:
        return None
    row = rows[0]
    if row["expires_at"] < time.time():
        return None
    return {"user_id": row["user_id"], "scopes": row["scopes"].split(","), "code": code}


def drop_capability(code):
    db.run("delete_cap", (hash_code(code),))
