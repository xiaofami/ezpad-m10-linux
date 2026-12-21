#!/bin/sh
# Make the SC2355 Bluetooth controller powered, pairable and discoverable at boot.
# rfkill state can otherwise leave hci0 soft-blocked after a previous toggle.
rfkill unblock bluetooth 2>/dev/null || true
for i in 1 2 3 4 5 6 7 8 9 10; do
    bluetoothctl power on >/dev/null 2>&1 || true
    if bluetoothctl show 2>/dev/null | grep -q 'Powered: yes'; then
        bluetoothctl pairable on >/dev/null 2>&1 || true
        bluetoothctl discoverable on >/dev/null 2>&1 || true
        exit 0
    fi
    sleep 1
done
exit 0
