#!/bin/sh
# run on the device as root
set -e
D="$(dirname "$0")"
mkdir -p /etc/systemd/system-generators
install -m 0755 "$D/ezpad-charger-ui.py" /usr/local/sbin/ezpad-charger-ui
install -m 0644 "$D/ezpad-charger-ui.service" /etc/systemd/system/ezpad-charger-ui.service
install -m 0644 "$D/charger.target" /etc/systemd/system/charger.target
install -m 0755 "$D/ezpad-charger-mode" /etc/systemd/system-generators/ezpad-charger-mode
touch /etc/ezpad-charger-mode.enabled
systemctl daemon-reload
systemctl enable ezpad-charger-ui.service >/dev/null 2>&1 || true
