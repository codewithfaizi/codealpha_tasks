# Deploying with auto scaling on AWS

Goal: when many people book at once, AWS starts extra servers by itself, and removes them when it is quiet.

This works because the app keeps no data on the server:
- login tokens are signed (any server can check them)
- all tickets are in a shared database (RDS)
- every server uses the same TICKET_SECRET
- `/health` lets the load balancer know which servers are alive

## 1. Security groups (EC2 -> Security Groups)
| Name | Inbound rule |
|---|---|
| alb-sg | HTTP 80 from anywhere |
| app-sg | Custom TCP 5002 from alb-sg |
| db-sg | PostgreSQL 5432 from app-sg |

## 2. Database (RDS)
1. Create database -> PostgreSQL -> Free tier template.
2. DB instance identifier `buspass-db`, set a master username and password.
3. Public access: No. Security group: db-sg.
4. Under Additional configuration, initial database name: `buspass`.
5. When it is ready, copy the endpoint (looks like `buspass-db.xxxx.us-east-1.rds.amazonaws.com`).

## 3. Launch template (EC2 -> Launch Templates)
1. Name `buspass-template`, image Amazon Linux 2023, type t2.micro or t3.micro.
2. Security group: app-sg.
3. Advanced details -> User data: paste `deploy/aws_user_data.sh` after changing the CHANGE values
   (GitHub username, database user, password, endpoint, secret, staff password).

## 4. Target group and load balancer
1. EC2 -> Target Groups -> Create: type Instances, HTTP, port 5002.
2. Health check path: `/health`. Create it without registering any instances.
3. EC2 -> Load Balancers -> Application Load Balancer, internet-facing, at least 2 availability zones, security group alb-sg.
4. Listener HTTP 80 -> forward to the target group.

## 5. Auto Scaling group
1. EC2 -> Auto Scaling Groups -> Create, pick `buspass-template`.
2. Choose at least 2 subnets (different zones).
3. Attach to the existing load balancer target group. Turn on ELB health checks.
4. Group size: desired 2, minimum 2, maximum 4.
5. Scaling policy: Target tracking, metric Average CPU utilization, target 50.

## 6. Test it
1. Open `http://<load-balancer-dns-name>/ui`. The bottom of the page shows which server answered. Refresh a few times and it changes.
2. Run the load test from your PC:
   `python load_test.py http://<load-balancer-dns-name> --users 100 --seconds 120`
3. In the Auto Scaling group -> Activity tab, watch new instances start when CPU goes above 50 percent.
4. Take screenshots of the load balancer, the target group with healthy servers, and the activity history for your video.

## 7. Clean up (important)
The load balancer and the database cost money when they are not covered by your free tier. After your demo and screenshots delete, in this order: Auto Scaling group, load balancer, target group, RDS database. Check the Billing page afterwards.

## Cheaper option (single server)
If you do not want to pay for a load balancer, run one EC2 server with `gunicorn -w 3 -b 0.0.0.0:5002 app:app` (SQLite works there) and explain auto scaling with screenshots of the design instead. The code is the same.
