#!/bin/sh
# One dump of the database into /backups, and the dumps older than a week removed. A dump gets its
# name only once it is complete. Put one back with: ./starr restore <file>
set -eu
umask 077
PGPASSWORD=$(cat /run/secrets/database_password)
export PGPASSWORD
file=/backups/starr-$(date +%Y-%m-%d-%H%M).dump
pg_dump --host db --username starr --dbname starr --format custom --file "$file.part"
mv "$file.part" "$file"
find /backups -name 'starr-*.dump*' -mtime +7 -delete
echo "saved $(basename "$file"), $(du -h "$file" | cut -f1)"
