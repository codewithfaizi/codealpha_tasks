import os
import sqlite3

DB_FILE = os.environ.get("TASK2_DB", "secure.db")

TABLES = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_enc TEXT NOT NULL,
    email_enc TEXT NOT NULL,
    phone_enc TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title_enc TEXT NOT NULL,
    body_enc TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS capabilities (
    code_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    scopes TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS security_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    layer TEXT,
    field TEXT,
    sample TEXT,
    ip TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

# name -> (sql, scope needed, is it tied to the logged in user)
# the app can only run queries from this list, no raw sql from outside
QUERIES = {
    "add_user": ("INSERT INTO users (username, password_enc, email_enc, phone_enc) VALUES (?, ?, ?, ?)", None, False),
    "find_user": ("SELECT id, username, password_enc FROM users WHERE username = ?", None, False),
    "get_profile": ("SELECT username, email_enc, phone_enc, created_at FROM users WHERE id = ?", "profile:read", True),
    "add_note": ("INSERT INTO notes (user_id, title_enc, body_enc) VALUES (?, ?, ?)", "vault:write", True),
    "get_notes": ("SELECT id, title_enc, body_enc, created_at FROM notes WHERE user_id = ? ORDER BY id DESC", "vault:read", True),
    "add_cap": ("INSERT INTO capabilities (code_hash, user_id, scopes, expires_at) VALUES (?, ?, ?, ?)", None, False),
    "find_cap": ("SELECT user_id, scopes, expires_at FROM capabilities WHERE code_hash = ?", None, False),
    "delete_cap": ("DELETE FROM capabilities WHERE code_hash = ?", None, False),
    "clean_caps": ("DELETE FROM capabilities WHERE expires_at < ?", None, False),
    "add_log": ("INSERT INTO security_log (layer, field, sample, ip) VALUES (?, ?, ?, ?)", None, False),
    "get_log": ("SELECT layer, field, sample, ip, created_at FROM security_log ORDER BY id DESC LIMIT 50", "profile:read", False),
    "count_by_layer": ("SELECT layer, COUNT(*) AS total FROM security_log GROUP BY layer", None, False),
    "count_users": ("SELECT COUNT(*) AS total FROM users", None, False),
}

_ready = False


def run(name, params=(), cap=None):
    global _ready
    sql, scope, own = QUERIES[name]

    if scope:
        if not cap or scope not in cap["scopes"]:
            raise PermissionError("capability code not allowed for " + name)
        if own:
            params = (cap["user_id"],) + tuple(params)

    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    try:
        if not _ready:
            conn.executescript(TABLES)
            _ready = True
        cur = conn.execute(sql, params)
        conn.commit()
        if sql.lstrip().upper().startswith("SELECT"):
            return [dict(r) for r in cur.fetchall()]
        return cur.lastrowid
    finally:
        conn.close()
