#!/bin/bash
# Paste this into the Launch Template "User data" box.
# Every new server the Auto Scaling Group creates runs it once at start.
# Change the three values marked CHANGE before using it.

dnf install -y python3-pip git
git clone https://github.com/CHANGE-YOUR-USERNAME/CodeAlpha_CloudBusPassSystem.git /opt/buspass
cd /opt/buspass
pip3 install -r requirements-aws.txt

cat > /etc/buspass.env <<ENV
DATABASE_URL=postgresql://CHANGE_USER:CHANGE_PASSWORD@CHANGE-RDS-ENDPOINT:5432/buspass
TICKET_SECRET=CHANGE-to-a-long-random-text-and-use-the-SAME-one-on-every-server
BUSPASS_STAFF_PASSWORD=CHANGE-staff-password
ENV

cat > /etc/systemd/system/buspass.service <<UNIT
[Unit]
Description=Cloud Bus Pass System
After=network.target

[Service]
WorkingDirectory=/opt/buspass
EnvironmentFile=/etc/buspass.env
ExecStart=/usr/local/bin/gunicorn -w 3 -b 0.0.0.0:5002 app:app
Restart=always

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable --now buspass
