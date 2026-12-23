#!/bin/sh
# On the server: switches to the version in this folder. If it does not come up, the version before it
# is started again, so a bad deployment costs a minute and not the link.
set -eu
export HOME=/root # where Docker finds how to open the image registry
cd "$(dirname "$0")"
versions=$(dirname "$PWD")
before=$(readlink "$versions/current" || true)

cloud-init status --wait >/dev/null || true # a new server first finishes setting itself up
/usr/local/sbin/starr-secrets
docker compose --env-file settings.env pull --quiet
if ! ./starr up; then
  docker compose --env-file settings.env logs --tail 20
  [ -z "$before" ] || "$versions/$before/starr" up
  echo "version $(basename "$PWD") did not start; running: ${before:-nothing}" >&2
  exit 1
fi
ln -sfn "$(basename "$PWD")" "$versions/current"
find "$versions" -mindepth 1 -maxdepth 1 -type d | sort | head -n -3 | xargs --no-run-if-empty rm -r
docker image prune --all --force >/dev/null
echo "version $(basename "$PWD") is running"
