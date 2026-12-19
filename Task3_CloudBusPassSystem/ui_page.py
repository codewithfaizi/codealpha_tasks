PAGE = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cloud Bus Pass System</title>
<style>
body { font-family: Arial, sans-serif; max-width: 980px; margin: 22px auto; padding: 0 14px; color: #222; }
h1 { font-size: 22px; margin-bottom: 4px; }
h3 { margin: 0 0 8px 0; }
.box { background: #f6f7f9; border: 1px solid #ddd; border-radius: 6px; padding: 12px; margin-bottom: 14px; }
input, select { padding: 7px; margin: 3px 3px 3px 0; min-width: 150px; }
button { padding: 8px 12px; margin: 3px 3px 3px 0; border: 0; border-radius: 5px; background: #0b5ed7; color: #fff; cursor: pointer; }
button.gray { background: #555; }
button.red { background: #b02a37; }
#msg { padding: 9px; border-radius: 5px; margin-bottom: 12px; display: none; font-weight: bold; white-space: pre-wrap; }
.good { background: #d1e7dd; }
.bad { background: #f8d7da; }
.ticket { display: flex; gap: 14px; background: #fff; border: 1px solid #ccc; border-radius: 6px; padding: 10px; margin: 8px 0; flex-wrap: wrap; }
.ticket img { width: 130px; height: 130px; }
.ticket .info { flex: 1; min-width: 220px; font-size: 14px; line-height: 1.6; }
.tag { display: inline-block; padding: 2px 8px; border-radius: 10px; background: #e2e3e5; font-size: 12px; }
.tag.active { background: #d1e7dd; }
.small { font-size: 12px; color: #555; word-break: break-all; }
pre { background: #111; color: #9fe870; padding: 10px; border-radius: 5px; white-space: pre-wrap; }
</style>
</head>
<body>
<h1>Cloud Bus Pass System</h1>
<div id="who">Not logged in</div>
<div id="msg"></div>

<div class="box" id="authbox">
<h3>Account</h3>
<input id="a_name" placeholder="name (register only)">
<input id="a_email" placeholder="email">
<input id="a_pass" type="password" placeholder="password (8+ chars)">
<button onclick="doRegister()">Register</button>
<button onclick="doLogin()">Login</button>
<button class="gray" onclick="doLogout()">Logout</button>
<div class="small">Conductor demo login: staff@buspass.local</div>
</div>

<div class="box" id="bookbox">
<h3>Book a ticket or pass</h3>
<select id="b_route" onchange="fillStops()"></select>
<select id="b_from"></select>
<select id="b_to"></select><br>
<select id="b_pass">
  <option value="single">Single ride</option>
  <option value="day">Day pass</option>
  <option value="week">Week pass</option>
  <option value="month">Month pass</option>
</select>
<select id="b_rider">
  <option value="adult">Adult</option>
  <option value="student">Student (25% off)</option>
  <option value="senior">Senior (50% off)</option>
</select>
<input id="b_date" type="date">
<button class="gray" onclick="getQuote()">Get price</button>
<button onclick="bookNow()">Pay and book</button>
<div id="quote" class="small" style="font-size:14px;margin-top:6px"></div>
</div>

<div class="box" id="ticketbox">
<h3>My tickets <button class="gray" onclick="loadTickets()">Refresh</button></h3>
<div id="tickets"></div>
</div>

<div class="box" id="staffbox" style="display:none">
<h3>Conductor: check a ticket</h3>
<input id="s_payload" placeholder="paste ticket payload, e.g. BP-XXXX.abcd..." style="min-width:340px">
<button onclick="checkTicket()">Verify</button>
<button class="gray" onclick="loadStats()">Sales stats</button>
<pre id="s_out">Verification result shows here.</pre>
</div>

<div class="small">Served by: <span id="server">...</span></div>

<script>
var token = "";
var role = "";
var routes = [];
var lastPrice = null;
var bookingKey = "";

function $(id) { return document.getElementById(id); }

function newKey() {
  var s = "";
  for (var i = 0; i < 20; i++) s += Math.floor(Math.random() * 36).toString(36);
  return s;
}

function say(text, good) {
  var m = $("msg");
  m.textContent = text;
  m.className = good ? "good" : "bad";
  m.style.display = "block";
}

async function api(method, url, data) {
  var headers = {"Content-Type": "application/json"};
  if (token) headers["Authorization"] = "Bearer " + token;
  var opts = {method: method, headers: headers};
  if (data) opts.body = JSON.stringify(data);
  var res = await fetch(url, opts);
  var json = await res.json();
  return {status: res.status, json: json};
}

async function doRegister() {
  var r = await api("POST", "/register", {name: $("a_name").value, email: $("a_email").value, password: $("a_pass").value});
  say(r.json.message || r.json.error, r.status == 201);
}

async function doLogin() {
  var r = await api("POST", "/login", {email: $("a_email").value, password: $("a_pass").value});
  if (r.json.token) {
    token = r.json.token;
    role = r.json.role;
    $("who").textContent = "Logged in as " + r.json.name + " (" + role + ")";
    $("staffbox").style.display = role == "staff" ? "block" : "none";
    say("Logged in", true);
    loadTickets();
  } else {
    say(r.json.error, false);
  }
}

function doLogout() {
  token = "";
  role = "";
  $("who").textContent = "Not logged in";
  $("staffbox").style.display = "none";
  $("tickets").textContent = "";
}

async function loadRoutes() {
  var res = await fetch("/routes");
  routes = await res.json();
  var sel = $("b_route");
  routes.forEach(function (r) {
    var o = document.createElement("option");
    o.value = r.id;
    o.textContent = r.name + " (" + r.description + ")";
    sel.appendChild(o);
  });
  fillStops();
}

function fillStops() {
  var route = routes.filter(function (r) { return r.id == $("b_route").value; })[0];
  ["b_from", "b_to"].forEach(function (id, n) {
    var sel = $(id);
    sel.innerHTML = "";
    route.stops.forEach(function (s) {
      var o = document.createElement("option");
      o.value = s.id;
      o.textContent = s.name;
      sel.appendChild(o);
    });
    sel.selectedIndex = n == 0 ? 0 : route.stops.length - 1;
  });
  lastPrice = null;
}

function tripData() {
  return {
    route_id: $("b_route").value, from_stop_id: $("b_from").value, to_stop_id: $("b_to").value,
    pass_type: $("b_pass").value, rider_type: $("b_rider").value, travel_date: $("b_date").value
  };
}

async function getQuote() {
  var d = tripData();
  var q = Object.keys(d).map(function (k) { return k + "=" + encodeURIComponent(d[k]); }).join("&");
  var r = await api("GET", "/quote?" + q);
  if (r.status != 200) { say(r.json.error, false); return; }
  var j = r.json;
  lastPrice = j.price;
  bookingKey = newKey();
  $("quote").textContent = "Distance " + j.distance_km + " km | single fare " + j.ride_fare + " | pass total " +
    j.pass_total + " | discount " + j.discount + " | YOU PAY " + j.price + " PKR | valid " + j.travel_date + " to " + j.valid_until;
}

async function bookNow() {
  if (!token) { say("Login first", false); return; }
  if (lastPrice === null) { await getQuote(); if (lastPrice === null) return; }
  var d = tripData();
  d.expected_price = lastPrice;
  d.idempotency_key = bookingKey;
  var r = await api("POST", "/tickets", d);
  if (r.status == 201 || r.status == 200) {
    say((r.json.payment || r.json.note) + " - ticket " + r.json.ticket.code, true);
    lastPrice = null;
    loadTickets();
  } else {
    say(r.json.error + (r.json.server_price ? " (server price " + r.json.server_price + ")" : ""), false);
  }
}

function line(parent, label, value) {
  var div = document.createElement("div");
  var b = document.createElement("b");
  b.textContent = label + ": ";
  div.appendChild(b);
  div.appendChild(document.createTextNode(value));
  parent.appendChild(div);
}

async function showQr(img, code) {
  var res = await fetch("/tickets/" + code + "/qr", {headers: {"Authorization": "Bearer " + token}});
  var blob = await res.blob();
  img.src = URL.createObjectURL(blob);
}

async function loadTickets() {
  if (!token) return;
  var r = await api("GET", "/tickets");
  var box = $("tickets");
  box.textContent = "";
  if (!r.json.length) { box.textContent = "No tickets yet."; return; }
  r.json.forEach(function (t) {
    var card = document.createElement("div");
    card.className = "ticket";
    var img = document.createElement("img");
    card.appendChild(img);
    showQr(img, t.code);
    var info = document.createElement("div");
    info.className = "info";
    var tag = document.createElement("span");
    tag.className = "tag " + t.status;
    tag.textContent = t.status;
    info.appendChild(tag);
    line(info, "Ticket", t.code);
    line(info, "Route", t.route + ": " + t.from + " to " + t.to);
    line(info, "Type", t.pass_type + " / " + t.rider_type + " / " + t.price + " PKR");
    line(info, "Valid", t.valid_from + " to " + t.valid_until);
    var p = document.createElement("div");
    p.className = "small";
    p.textContent = "QR text: " + t.qr_payload;
    info.appendChild(p);
    if (t.status == "active") {
      var rb = document.createElement("button");
      rb.className = "red";
      rb.textContent = "Lost / stolen - replace";
      rb.onclick = function () { replaceTicket(t.code); };
      var cb = document.createElement("button");
      cb.className = "gray";
      cb.textContent = "Cancel";
      cb.onclick = function () { cancelTicket(t.code); };
      info.appendChild(rb);
      info.appendChild(cb);
    }
    card.appendChild(info);
    box.appendChild(card);
  });
}

async function replaceTicket(code) {
  var r = await api("POST", "/tickets/" + code + "/replace");
  say(r.json.message || r.json.error, r.status == 201);
  loadTickets();
}

async function cancelTicket(code) {
  var r = await api("POST", "/tickets/" + code + "/cancel");
  say(r.json.message ? r.json.message + " Refund: " + r.json.refund : r.json.error, r.status == 200);
  loadTickets();
}

async function checkTicket() {
  var r = await api("POST", "/verify", {payload: $("s_payload").value});
  $("s_out").textContent = "HTTP " + r.status + " " + JSON.stringify(r.json, null, 2);
}

async function loadStats() {
  var r = await api("GET", "/admin/stats");
  $("s_out").textContent = JSON.stringify(r.json, null, 2);
}

fetch("/health").then(function (r) { return r.json(); }).then(function (j) { $("server").textContent = j.server; });
var now = new Date();
$("b_date").value = now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0") + "-" + String(now.getDate()).padStart(2, "0");
loadRoutes();
</script>
</body>
</html>"""
