import sqlite3

conn = sqlite3.connect(":memory:")
conn.execute("CREATE TABLE users (username TEXT, password TEXT)")
conn.execute("INSERT INTO users VALUES ('admin', 'SuperSecret123')")
conn.execute("INSERT INTO users VALUES ('ali', 'ali12345')")


def bad_login(username, password):
    sql = "SELECT * FROM users WHERE username = '" + username + "' AND password = '" + password + "'"
    return conn.execute(sql).fetchall()


def good_login(username, password):
    sql = "SELECT * FROM users WHERE username = ? AND password = ?"
    return conn.execute(sql, (username, password)).fetchall()


attacks = [
    ("admin' --", "anything"),
    ("x", "' OR '1'='1"),
    ("x' UNION SELECT username, password FROM users --", "x"),
]

for user, pw in attacks:
    print("Attack input:", user, "|", pw)
    print("  string-built query ->", bad_login(user, pw))
    print("  parameterized query ->", good_login(user, pw))
    print()
