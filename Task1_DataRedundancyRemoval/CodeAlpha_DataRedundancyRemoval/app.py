import os
import sqlite3
from flask import Flask, request, jsonify, g
from validator import normalize, record_hash, classify

app = Flask(__name__)
DB_FILE = os.environ.get("DB_PATH", "data.db")

TABLES = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL UNIQUE,
    record_hash TEXT NOT NULL UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS rejected_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_name TEXT,
    raw_email TEXT,
    raw_phone TEXT,
    label TEXT,
    reason TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Data Redundancy Removal System</title>
<style>
body { font-family: Arial, sans-serif; max-width: 900px; margin: 30px auto; padding: 0 15px; }
h1 { font-size: 22px; }
input { padding: 8px; margin: 4px 4px 4px 0; width: 200px; }
button { padding: 9px 14px; margin: 4px 4px 4px 0; border: 0; border-radius: 5px; background: #0b5ed7; color: #fff; cursor: pointer; }
button.gray { background: #555; }
#msg { margin: 12px 0; padding: 10px; border-radius: 5px; display: none; font-weight: bold; }
.ok { background: #d1e7dd; }
.dup { background: #fff3cd; }
.bad { background: #f8d7da; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 20px; }
td, th { border: 1px solid #ccc; padding: 6px; font-size: 14px; text-align: left; }
th { background: #eee; }
.cards { display: flex; gap: 10px; flex-wrap: wrap; }
.card { flex: 1; min-width: 140px; background: #f1f3f5; padding: 10px; border-radius: 6px; text-align: center; }
.card b { display: block; font-size: 24px; }
</style>
</head>
<body>
<h1>Data Redundancy Removal System</h1>

<div class="cards">
  <div class="card"><b id="c_unique">0</b>Stored unique</div>
  <div class="card"><b id="c_red">0</b>Redundant blocked</div>
  <div class="card"><b id="c_fp">0</b>False positive blocked</div>
</div>

<h3>Add a record</h3>
<input id="name" placeholder="Name">
<input id="email" placeholder="Email">
<input id="phone" placeholder="Phone">
<br>
<button onclick="addRecord()">Add record</button>
<button class="gray" onclick="loadSample()">Load sample data</button>
<div id="msg"></div>

<h3>Stored unique records</h3>
<table id="rec_table"></table>

<h3>Rejected records</h3>
<table id="rej_table"></table>

<script>
var sample = [
  {name: "Ahmed Raza", email: "ahmed@gmail.com", phone: "03001112223"},
  {name: "Sara Malik", email: "sara@yahoo.com", phone: "03211234567"},
  {name: "ahmed  raza", email: "AHMED@gmail.com", phone: "0300-1112223"},
  {name: "Bilal", email: "bilal@mailinator.com", phone: "03331234567"},
  {name: "Zara Noor", email: "zara@gmail.com", phone: "+92 345 7654321"}
];

function showMsg(text, cls) {
  var m = document.getElementById("msg");
  m.className = cls;
  m.style.display = "block";
  m.textContent = text;
}

async function send(url, data) {
  var res = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data)
  });
  return res.json();
}

async function addRecord() {
  var d = await send("/add", {
    name: document.getElementById("name").value,
    email: document.getElementById("email").value,
    phone: document.getElementById("phone").value
  });
  var cls = "bad";
  if (d.label == "VALID_UNIQUE") cls = "ok";
  if (d.label == "REDUNDANT") cls = "dup";
  showMsg(d.label + " - " + d.reason, cls);
  refresh();
}

async function loadSample() {
  var d = await send("/bulk", sample);
  var s = d.summary;
  showMsg("Unique: " + s.VALID_UNIQUE + ", Redundant: " + s.REDUNDANT + ", False positive: " + s.FALSE_POSITIVE, "ok");
  refresh();
}

function drawTable(id, cols, rows) {
  var html = "<tr>";
  cols.forEach(function (c) { html += "<th>" + c + "</th>"; });
  html += "</tr>";
  rows.forEach(function (r) {
    html += "<tr>";
    cols.forEach(function (c) { html += "<td>" + (r[c] || "") + "</td>"; });
    html += "</tr>";
  });
  document.getElementById(id).innerHTML = html;
}

async function refresh() {
  var stats = await (await fetch("/stats")).json();
  document.getElementById("c_unique").textContent = stats.stored_unique;
  document.getElementById("c_red").textContent = stats.redundant;
  document.getElementById("c_fp").textContent = stats.false_positive;

  var recs = await (await fetch("/records")).json();
  drawTable("rec_table", ["id", "name", "email", "phone"], recs);

  var rej = await (await fetch("/rejected")).json();
  drawTable("rej_table", ["raw_name", "raw_email", "raw_phone", "label", "reason"], rej);
}

refresh();
</script>
</body>
</html>"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_FILE)
        g.db.row_factory = sqlite3.Row
        g.db.executescript(TABLES)
    return g.db


@app.teardown_appcontext
def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def handle_record(raw):
    db = get_db()
    clean = normalize(raw)
    old_rows = db.execute("SELECT * FROM records").fetchall()
    label, reason = classify(clean, old_rows)

    if label == "VALID_UNIQUE":
        try:
            db.execute(
                "INSERT INTO records (name, email, phone, record_hash) VALUES (?, ?, ?, ?)",
                (clean["name"], clean["email"], clean["phone"], record_hash(clean)),
            )
            db.commit()
        except sqlite3.IntegrityError:
            label = "REDUNDANT"
            reason = "blocked by database unique constraint"

    if label != "VALID_UNIQUE":
        db.execute(
            "INSERT INTO rejected_log (raw_name, raw_email, raw_phone, label, reason) VALUES (?, ?, ?, ?, ?)",
            (raw.get("name"), raw.get("email"), raw.get("phone"), label, reason),
        )
        db.commit()

    return {
        "input": raw,
        "label": label,
        "reason": reason,
        "inserted": label == "VALID_UNIQUE",
    }


@app.route("/")
def home():
    return jsonify({
        "service": "Data Redundancy Removal System",
        "endpoints": ["POST /add", "POST /bulk", "GET /records", "GET /rejected", "GET /stats", "GET /ui"],
    })


@app.route("/ui")
def ui():
    return PAGE


@app.route("/add", methods=["POST"])
def add():
    data = request.get_json(force=True, silent=True) or {}
    result = handle_record(data)
    status = 201 if result["inserted"] else 409
    return jsonify(result), status


@app.route("/bulk", methods=["POST"])
def bulk():
    items = request.get_json(force=True, silent=True) or []
    results = [handle_record(item) for item in items]
    summary = {"VALID_UNIQUE": 0, "REDUNDANT": 0, "FALSE_POSITIVE": 0}
    for r in results:
        summary[r["label"]] += 1
    return jsonify({"summary": summary, "results": results})


@app.route("/records")
def records():
    rows = get_db().execute("SELECT id, name, email, phone, created_at FROM records").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/rejected")
def rejected():
    rows = get_db().execute("SELECT * FROM rejected_log ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/stats")
def stats():
    db = get_db()
    unique = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]
    total = db.execute("SELECT COUNT(*) FROM rejected_log").fetchone()[0]
    redundant = db.execute("SELECT COUNT(*) FROM rejected_log WHERE label = 'REDUNDANT'").fetchone()[0]
    fake = db.execute("SELECT COUNT(*) FROM rejected_log WHERE label = 'FALSE_POSITIVE'").fetchone()[0]
    return jsonify({
        "stored_unique": unique,
        "rejected_total": total,
        "redundant": redundant,
        "false_positive": fake,
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
