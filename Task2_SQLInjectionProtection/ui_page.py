PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>SQL Injection Protection Demo</title>
<style>
body { font-family: Arial, sans-serif; max-width: 960px; margin: 25px auto; padding: 0 15px; color: #222; }
h1 { font-size: 22px; }
h3 { margin-bottom: 6px; }
.box { background: #f6f7f9; border: 1px solid #ddd; border-radius: 6px; padding: 12px; margin-bottom: 14px; }
input { padding: 7px; margin: 3px 3px 3px 0; width: 190px; }
button { padding: 8px 12px; margin: 3px 3px 3px 0; border: 0; border-radius: 5px; background: #0b5ed7; color: #fff; cursor: pointer; }
button.red { background: #b02a37; }
button.gray { background: #555; }
pre { background: #111; color: #9fe870; padding: 10px; border-radius: 5px; white-space: pre-wrap; word-break: break-all; min-height: 60px; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 1px solid #ccc; padding: 5px; font-size: 13px; text-align: left; word-break: break-all; }
th { background: #eee; }
#status { font-weight: bold; }
</style>
</head>
<body>
<h1>SQL Injection Protection System</h1>
<p id="status">Not logged in</p>

<div class="box">
<h3>1. Register</h3>
<input id="r_user" placeholder="username">
<input id="r_pass" type="password" placeholder="password (8+ chars)">
<input id="r_mail" placeholder="email">
<input id="r_phone" placeholder="phone">
<button onclick="registerUser()">Register</button>
</div>

<div class="box">
<h3>2. Login (gets a capability code)</h3>
<input id="l_user" placeholder="username">
<input id="l_pass" type="password" placeholder="password">
<button onclick="loginUser()">Login</button>
<button class="gray" onclick="logoutUser()">Logout</button>
</div>

<div class="box">
<h3>3. Encrypted vault</h3>
<input id="v_title" placeholder="title">
<input id="v_secret" placeholder="secret text">
<button onclick="saveNote()">Save note</button>
<button class="gray" onclick="call('GET','/vault')">Show my notes (decrypted)</button>
<button class="gray" onclick="call('GET','/vault/raw')">Show what the database stores</button>
<button class="gray" onclick="call('GET','/profile')">My profile</button>
</div>

<div class="box">
<h3>4. Attack tests</h3>
<button class="red" onclick="attackLoginUser()">Login: ' OR '1'='1' -- as username</button>
<button class="red" onclick="attackLoginPass()">Login: injection in password</button>
<button class="red" onclick="attackUnion()">Register: UNION SELECT in username</button>
<button class="red" onclick="attackDrop()">Register: DROP TABLE in username</button>
<button class="red" onclick="attackNoCap()">Open vault with no capability code</button>
</div>

<h3>Result</h3>
<pre id="out">Responses show up here.</pre>

<h3>Security stats</h3>
<button class="gray" onclick="loadStats()">Refresh stats</button>
<button class="gray" onclick="loadLog()">Show attack log (needs login)</button>
<pre id="stats"></pre>
<table id="log"></table>

<script>
var cap = "";

function val(id) { return document.getElementById(id).value; }

async function call(method, url, data, useCap) {
  var headers = {"Content-Type": "application/json"};
  if (useCap !== false && cap) headers["X-Capability"] = cap;
  var opts = {method: method, headers: headers};
  if (data) opts.body = JSON.stringify(data);
  var res = await fetch(url, opts);
  var json = await res.json();
  document.getElementById("out").textContent = method + " " + url + "  ->  HTTP " + res.status + "\\n" + JSON.stringify(json, null, 2);
  loadStats();
  return json;
}

async function registerUser() {
  await call("POST", "/register", {username: val("r_user"), password: val("r_pass"), email: val("r_mail"), phone: val("r_phone")}, false);
}

async function loginUser() {
  var j = await call("POST", "/login", {username: val("l_user"), password: val("l_pass")}, false);
  if (j.capability) {
    cap = j.capability;
    document.getElementById("status").textContent = "Logged in. Capability code: " + cap.slice(0, 12) + "...";
  }
}

async function logoutUser() {
  await call("POST", "/logout", {});
  cap = "";
  document.getElementById("status").textContent = "Not logged in";
}

async function saveNote() {
  await call("POST", "/vault", {title: val("v_title"), secret: val("v_secret")});
}

function attackLoginUser() { call("POST", "/login", {username: "admin' OR '1'='1' --", password: "x"}, false); }
function attackLoginPass() { call("POST", "/login", {username: val("l_user") || "someone", password: "' OR '1'='1"}, false); }
function attackUnion() { call("POST", "/register", {username: "x' UNION SELECT password_enc FROM users --", password: "12345678", email: "a@b.com", phone: "03001234567"}, false); }
function attackDrop() { call("POST", "/register", {username: "x'; DROP TABLE users; --", password: "12345678", email: "a@b.com", phone: "03001234567"}, false); }
async function attackNoCap() {
  var res = await fetch("/vault");
  var json = await res.json();
  document.getElementById("out").textContent = "GET /vault (no capability code)  ->  HTTP " + res.status + "\\n" + JSON.stringify(json, null, 2);
  loadStats();
}

async function loadStats() {
  var res = await fetch("/security-stats");
  var s = await res.json();
  document.getElementById("stats").textContent = JSON.stringify(s, null, 2);
}

async function loadLog() {
  var table = document.getElementById("log");
  table.innerHTML = "";
  if (!cap) { table.textContent = "Login first."; return; }
  var res = await fetch("/security-log", {headers: {"X-Capability": cap}});
  var rows = await res.json();
  var cols = ["created_at", "layer", "field", "sample", "ip"];
  var head = table.insertRow();
  cols.forEach(function (c) { var th = document.createElement("th"); th.textContent = c; head.appendChild(th); });
  rows.forEach(function (r) {
    var tr = table.insertRow();
    cols.forEach(function (c) { tr.insertCell().textContent = r[c]; });
  });
}

loadStats();
</script>
</body>
</html>"""
