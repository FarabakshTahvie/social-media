#!/usr/bin/env bash
set -euo pipefail

APP_DIR=/var/www/slidegen/app
BRANCH="${BRANCH:-main}"
FORCE="${FORCE:-0}"
export UV_CACHE_DIR=/var/www/slidegen/.cache/uv
export PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers

cd "$APP_DIR"

if [[ -n "$(git status --porcelain)" ]]; then
    echo "ERROR: working tree has local changes; aborting." >&2
    exit 1
fi

if [[ "$FORCE" != "1" ]]; then
    ACTIVE="$(sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" "$APP_DIR/.venv/bin/python" manage.py active_work)"
    if [[ "${ACTIVE:-0}" -gt 0 ]]; then
        echo "ایجنتی در حال کار است (${ACTIVE})؛ بعداً یا با FORCE=1 اجرا کن." >&2
        exit 1
    fi
fi

git fetch origin "$BRANCH"
git reset --hard "origin/$BRANCH"

sudo -u www-data env UV_CACHE_DIR="$UV_CACHE_DIR" uv sync --frozen --no-dev
sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" uv run playwright install chromium
sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" uv run python manage.py collectstatic --noinput
sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" uv run python manage.py migrate --noinput
sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH="$PLAYWRIGHT_BROWSERS_PATH" uv run python manage.py seed_models

install -m 0644 deploy/slidegen.service /etc/systemd/system/slidegen.service
install -m 0644 deploy/slidegen-celery.service /etc/systemd/system/slidegen-celery.service
install -m 0644 deploy/slidegen-celery-site.service /etc/systemd/system/slidegen-celery-site.service
install -m 0644 deploy/slidegen-backup.service /etc/systemd/system/slidegen-backup.service
install -m 0644 deploy/slidegen-backup.timer /etc/systemd/system/slidegen-backup.timer

systemctl daemon-reload
systemctl enable slidegen slidegen-celery slidegen-celery-site slidegen-backup.timer
systemctl restart slidegen slidegen-celery slidegen-celery-site
systemctl start slidegen-backup.timer

for i in $(seq 1 20); do
    if curl -fsS -H "Host: ai.farabakhshtahvieh.com" http://127.0.0.1:8001/health/ >/dev/null; then
        echo "Slidegen update healthy."
        exit 0
    fi
    sleep 1
done

echo "ERROR: health check failed." >&2
exit 1
