#!/bin/sh
# Quick Wi-Fi SSH helper for the EZpad M10.
# Usage: EZPAD_HOST=<tablet-ip> tools/ezpad-ssh.sh [ssh args...]
HOST=${EZPAD_HOST:?set EZPAD_HOST to the tablet IP address}
exec ssh -o BatchMode=yes -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null -o ConnectTimeout=6 \
    "root@$HOST" "$@"
