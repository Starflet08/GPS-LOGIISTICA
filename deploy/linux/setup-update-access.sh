#!/usr/bin/env bash
set -euo pipefail
test "$(id -u)" = 0
test -f /root/hp-logistica-transfer/server_update.py
test -f /root/hp-logistica-transfer/hp-logistica-updates.pub
test ! -e /usr/local/sbin/hp-logistica-deploy
test ! -e /etc/sudoers.d/hp-logistica-deploy
useradd --system --create-home --home-dir /var/lib/hp-logistica-deploy --shell /bin/sh hp-logistica-deploy
install -o root -g root -m 755 /root/hp-logistica-transfer/server_update.py /usr/local/sbin/hp-logistica-deploy
install -d -o hp-logistica-deploy -g hp-logistica-deploy -m 700 /var/lib/hp-logistica-deploy/.ssh
printf 'restrict,command="sudo -n /usr/local/sbin/hp-logistica-deploy" %s\n' "$(cat /root/hp-logistica-transfer/hp-logistica-updates.pub)" > /var/lib/hp-logistica-deploy/.ssh/authorized_keys
chown hp-logistica-deploy:hp-logistica-deploy /var/lib/hp-logistica-deploy/.ssh/authorized_keys
chmod 600 /var/lib/hp-logistica-deploy/.ssh/authorized_keys
printf '%s\n' 'hp-logistica-deploy ALL=(root) NOPASSWD: /usr/local/sbin/hp-logistica-deploy' > /root/hp-logistica-transfer/sudoers-deploy
visudo -cf /root/hp-logistica-transfer/sudoers-deploy
install -o root -g root -m 440 /root/hp-logistica-transfer/sudoers-deploy /etc/sudoers.d/hp-logistica-deploy
