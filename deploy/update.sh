#!/usr/bin/env bash
set -euo pipefail
BASE=/var/www/slidegen; APP=$BASE/app; PY=$APP/.venv/bin/python; UV=/usr/local/bin/uv
www() {
  sudo -u www-data -H env \
    HOME="$BASE" \
    UV_CACHE_DIR="$BASE/.cache/uv" \
    UV_PYTHON_INSTALL_DIR="$BASE/.uv/python" \
    PLAYWRIGHT_BROWSERS_PATH="$BASE/browsers" \
    PYTHONUTF8=1 \
    "$@"
}
main() {
  cd "$APP"
  echo "=== Slidegen update ==="
  if [ -n "$(www git status --porcelain)" ]; then
    echo "ERROR: uncommitted changes on server"
    www git status --short
    exit 1
  fi
  if [ "${FORCE:-0}" != "1" ]; then
    busy=$(www "$PY" manage.py active_work | tail -n1)
    if [ "${busy:-0}" != "0" ]; then
      echo "ERROR: $busy agent run(s) active. Wait or run: FORCE=1 $0"
      exit 1
    fi
  fi
  PREV=$(www git rev-parse HEAD); echo "PREV: $PREV"
  www git fetch origin main
  www git reset --hard origin/main
  NEW=$(www git rev-parse HEAD); echo "NEW:  $NEW"
  www "$UV" sync --frozen --no-dev -q
  www "$APP/.venv/bin/playwright" install chromium
  www "$PY" manage.py collectstatic --noinput -v0
  www "$PY" manage.py migrate --noinput
  www "$PY" manage.py seed_models
  install -m 644 deploy/slidegen.service deploy/slidegen-celery.service deploy/slidegen-celery-site.service /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable slidegen slidegen-celery slidegen-celery-site >/dev/null 2>&1
  systemctl restart slidegen slidegen-celery slidegen-celery-site
  ok=0
  for i in $(seq 1 15); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Host: ai.farabakhshtahvieh.com' http://127.0.0.1:8001/health/ || echo 000)
    echo "health $i/15: HTTP $code"
    [ "$code" = 200 ] && ok=1 && break
    sleep 2
  done
  if [ "$ok" != 1 ]; then
    echo "ERROR: health check failed. rollback: cd $APP && sudo -u www-data git reset --hard $PREV && systemctl restart slidegen slidegen-celery slidegen-celery-site"
    exit 1
  fi
  echo "=== Done: $PREV -> $NEW ==="
}
main "$@"
exit
