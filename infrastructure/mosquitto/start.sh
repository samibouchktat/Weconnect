#!/bin/sh
set -eu
umask 077
mosquitto_passwd -b -c /run/weconnect/passwords weconnect-dev "${MOSQUITTO_PASSWORD:?Missing local broker credential}"
chown mosquitto:mosquitto /run/weconnect/passwords /mosquitto/data
exec mosquitto -c /mosquitto/config/mosquitto.conf
