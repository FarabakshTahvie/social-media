#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR=/var/backups/slidegen
APP_DIR=/var/www/slidegen/app
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"

sudo -u postgres pg_dump -Fc slidegen > "$BACKUP_DIR/slidegen-${STAMP}.dump"
tar -czf "$BACKUP_DIR/media-${STAMP}.tar.gz" -C "$APP_DIR" media/resume/images media/skills

find "$BACKUP_DIR" -type f -mtime +7 -delete
echo "Backup done: ${STAMP}"
