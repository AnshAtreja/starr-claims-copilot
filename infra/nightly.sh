#!/bin/sh
# Runs a command once a day at a set time, for example: nightly.sh 02:30 sh /backup.sh
# When it fails, the container's log says so and it runs again the next night.
set -u
at=$1
shift
while :; do
  now=$(date +%s)
  next=$(date -d "$at" +%s)
  [ "$next" -gt "$now" ] || next=$((next + 86400)) # today's time has passed
  sleep $((next - now))
  "$@" || echo "failed with exit code $?: $*"
done
