# CodeAlpha_SQLInjectionProtection

CodeAlpha Cloud Computing Internship - Task 2: Detecting Data Leaks Using SQL Injection.

A small Flask + SQLite system that keeps user data safe from SQL injection and stops data leaks.

## What it does
- Sensitive data (email, phone, password hash, vault notes) is stored with AES-256-GCM encryption
- Passwords are hashed with scrypt first, and the hash is then AES encrypted too
- Layer 1: input filter that rejects SQL injection patterns (quotes, --, UNION SELECT, OR 1=1, DROP etc.)
- Layer 2: capability codes + parameterized queries. Only queries from a fixed list can run, and protected ones need a valid capability code
- Every blocked attack is saved in a security log
- Login lockout after 5 wrong attempts
- Works over the internet (runs on 0.0.0.0:5001)

## Run
    pip install -r requirements.txt
    python app.py
Open http://127.0.0.1:5001/ui

## Tests and demo
    python tests/test_security.py
    python attack_demo.py

## Main endpoints
POST /register, POST /login, POST /logout, GET /profile, POST /vault, GET /vault,
GET /vault/raw, GET /security-log, GET /security-stats, GET /ui

Protected endpoints need the header `X-Capability: <code from /login>`.

## Note
The AES key is created in `secret.key` on first run. Do not upload it to GitHub (it is in .gitignore).
On a server you can set it with the AES_KEY environment variable (base64 of 32 bytes).
