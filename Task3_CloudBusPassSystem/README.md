# CodeAlpha_CloudBusPassSystem

CodeAlpha Cloud Computing Internship - Task 3: Cloud-Based Bus Pass System.

Online bus ticket and pass booking made to run on the cloud and handle heavy traffic.

## How each requirement is handled
| Requirement | What the code does |
|---|---|
| Online booking on the cloud | Flask API + web page (`/ui`), deployable on AWS EC2 |
| Incorrect pricing | Price is worked out on the server from the fare table (`pricing.py`). The client only sends an `expected_price` which must match, otherwise the booking is refused |
| Ticket theft | Every ticket has an HMAC signature, tickets belong to one account, single tickets work once (atomic update), passes scanned twice within 3 minutes are flagged, conductor sees passenger name and rider type |
| Ticket loss | Tickets are stored on the server and can be opened again any time. "Lost / stolen" blocks the old code and issues a new one |
| Double charging | Each booking has an idempotency key, so a retry returns the same ticket |
| High traffic | App is stateless (signed login tokens, shared database), has `/health`, runs under gunicorn, auto scaling guide in `deploy/` |
| Scalability and reliability | Auto Scaling group + load balancer + RDS, load test script included |
| Test and deploy | `tests/test_buspass.py`, `load_test.py`, `deploy/` |

## Run on your PC
    pip install -r requirements.txt
    python tests/test_buspass.py
    python app.py
Open http://127.0.0.1:5002/ui

Conductor login: `staff@buspass.local` / `Staff@12345` (set BUSPASS_STAFF_PASSWORD to change it).

## Load test
    python load_test.py http://127.0.0.1:5002 --users 30 --seconds 15

## Prices
single fare = max(30, 20 + 5 x km), day pass = 3 fares, week = 12, month = 40.
Student 25% off, senior 50% off. Sample routes and distances are made-up demo data.

## Notes
- Payment is simulated. A real system would call a payment gateway.
- Student / senior discounts need a document check by the conductor, which is why the rider type is shown on verification.
- For several servers set the same TICKET_SECRET on all of them and use PostgreSQL through DATABASE_URL.
- The failed-login counter is kept in each server's memory, so with many servers use something shared (like Redis) in a bigger system.
