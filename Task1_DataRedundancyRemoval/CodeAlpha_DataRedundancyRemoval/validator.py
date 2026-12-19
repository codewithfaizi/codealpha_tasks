"""Validation + redundancy detection logic."""
import re, hashlib
from difflib import SequenceMatcher

EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
FAKE_NAMES = {"test", "asdf", "qwerty", "xxx", "abc", "none", "null", "n/a"}
FAKE_DOMAINS = {"mailinator.com", "tempmail.com", "10minutemail.com", "example.com"}

def normalize(rec):
    name = re.sub(r"\s+", " ", str(rec.get("name", "")).strip().lower())
    email = str(rec.get("email", "")).strip().lower()
    phone = re.sub(r"\D", "", str(rec.get("phone", "")))
    if phone.startswith("92") and len(phone) == 12:   # +92 3xx -> 03xx (Pakistan)
        phone = "0" + phone[2:]
    return {"name": name, "email": email, "phone": phone}

def record_hash(n):
    return hashlib.sha256(f"{n['name']}|{n['email']}|{n['phone']}".encode()).hexdigest()

def validate(n):
    """Return list of reasons the record is FALSE / invalid data."""
    errs = []
    if len(n["name"]) < 2 or n["name"] in FAKE_NAMES or n["name"].isdigit():
        errs.append("invalid or fake name")
    if not EMAIL_RE.match(n["email"]):
        errs.append("invalid email format")
    elif n["email"].split("@")[1] in FAKE_DOMAINS:
        errs.append("disposable/fake email domain")
    if not (10 <= len(n["phone"]) <= 13):
        errs.append("invalid phone number")
    return errs

def similarity(a, b):
    return SequenceMatcher(None, a, b).ratio()

def classify(n, existing_rows, threshold=0.90):
    """
    Returns (label, reason)
      VALID_UNIQUE   -> safe to append
      REDUNDANT      -> duplicate of existing data (blocked)
      FALSE_POSITIVE -> invalid / fake data (blocked)
    """
    errs = validate(n)
    if errs:
        return "FALSE_POSITIVE", "; ".join(errs)
    h = record_hash(n)
    for r in existing_rows:
        if r["record_hash"] == h:
            return "REDUNDANT", f"exact duplicate of record id {r['id']}"
        if r["email"] == n["email"]:
            return "REDUNDANT", f"email already exists (id {r['id']})"
        if r["phone"] == n["phone"]:
            return "REDUNDANT", f"phone already exists (id {r['id']})"
        if similarity(r["name"], n["name"]) >= threshold and r["phone"][-7:] == n["phone"][-7:]:
            return "REDUNDANT", f"near-duplicate of record id {r['id']}"
    return "VALID_UNIQUE", "new verified record"
