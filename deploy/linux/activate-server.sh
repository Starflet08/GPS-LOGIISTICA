#!/usr/bin/env bash
set -euo pipefail

app=/opt/hp-logistica
transfer=/root/hp-logistica-transfer
snapshot="$transfer/20261215-154910"
test "$(id -u)" = 0
test -f "$snapshot/.env"
test -f "$app/.venv/bin/gunicorn"
test ! -e /etc/nginx/sites-enabled/hp-logistica

install -d -o hp-logistica -g hp-logistica -m 700 "$app/data"
install -o root -g hp-logistica -m 640 "$snapshot/.env" "$app/.env"
for name in flotas.sqlite3 role_permissions.sqlite3 users_sessions.sqlite3; do
    if test -f "$snapshot/data/$name"; then
        install -o hp-logistica -g hp-logistica -m 600 "$snapshot/data/$name" "$app/data/$name"
    fi
done
install -o root -g root -m 644 "$transfer/app.py" "$app/app.py"
install -d -o root -g root -m 755 "$app/deploy/linux"
install -o root -g root -m 644 "$transfer/linux/gunicorn.conf.py" "$app/deploy/linux/gunicorn.conf.py"
install -o root -g root -m 644 "$transfer/linux/hp-logistica.service" /etc/systemd/system/hp-logistica.service
install -o root -g root -m 644 "$transfer/linux/nginx-ip-5443.conf" /etc/nginx/sites-available/hp-logistica
ln -s /etc/nginx/sites-available/hp-logistica /etc/nginx/sites-enabled/hp-logistica
nginx -t
systemctl daemon-reload
systemctl enable --now hp-logistica
ufw allow 5443/tcp comment 'Logistica HP HTTPS'
systemctl reload nginx
systemctl is-enabled hp-logistica
systemctl is-active hp-logistica
