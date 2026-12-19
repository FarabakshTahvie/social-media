# راه‌اندازی اولیه‌ی سرور Slidegen (`ai.farabakhshtahvieh.com`)

1. ساخت دیتابیس و کاربر در PostgreSQL:
```bash
sudo -u postgres psql -c "CREATE USER slidegen WITH PASSWORD 'CHANGE_ME';"
sudo -u postgres psql -c "CREATE DATABASE slidegen OWNER slidegen;"
```

2. ساخت پوشه‌ها و دریافت پروژه:
```bash
mkdir -p /var/www/slidegen /var/www/slidegen/browsers /var/www/slidegen/.cache/uv /var/backups/slidegen
chown -R www-data:www-data /var/www/slidegen
sudo -u www-data git clone https://github.com/FarabakshTahvie/social-media.git /var/www/slidegen/app
```

3. نصب `uv` و Python 3.13 و وابستگی‌ها:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
sudo -u www-data env UV_CACHE_DIR=/var/www/slidegen/.cache/uv bash -c "cd /var/www/slidegen/app && uv python install 3.13 && uv sync --frozen --no-dev"
```

4. نصب Chromium و وابستگی‌های سیستمی:
```bash
/var/www/slidegen/app/.venv/bin/playwright install-deps chromium
sudo -u www-data env PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers /var/www/slidegen/app/.venv/bin/playwright install chromium
```

5. ساخت `.env` در `/var/www/slidegen/app/.env`:
```env
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<تصادفی>
DJANGO_ALLOWED_HOSTS=ai.farabakhshtahvieh.com
CSRF_TRUSTED_ORIGINS=https://ai.farabakhshtahvieh.com
DATABASE_URL=postgres://slidegen:***@127.0.0.1:5432/slidegen
FIELD_ENCRYPTION_KEY=<Fernet؛ حتماً نسخه‌ی پشتیبان امن جداگانه نگه دارید>
LANGGRAPH_CHECKPOINT_URL=postgres://slidegen:***@127.0.0.1:5432/slidegen
LANGGRAPH_CHECKPOINTER=postgres
REDIS_URL=redis://127.0.0.1:6379/2
PUBLIC_BASE_URL=https://ai.farabakhshtahvieh.com
TRANSCRIBE_API_TOKEN=<تصادفی>
FARABAKHSH_BASE_URL=https://farabakhshtahvieh.com
FARABAKHSH_SYNC_TOKEN=<تصادفی؛ برابر CONTENT_SYNC_TOKEN فرابخش>
PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers
SECURE_HSTS_SECONDS=0
```

> **هشدار:** اگر `FIELD_ENCRYPTION_KEY` گم شود، کلیدهای API ذخیره‌شده در دیتابیس قابل بازیابی نیستند.

6. مایگریشن، seed، ادمین و static:
```bash
cd /var/www/slidegen/app
sudo -u www-data uv run python manage.py migrate --noinput
sudo -u www-data uv run python manage.py seed_models
sudo -u www-data uv run python manage.py createsuperuser
sudo -u www-data uv run python manage.py collectstatic --noinput
```

7. نصب unitها، nginx و SSL:
```bash
cp deploy/slidegen*.service deploy/slidegen-backup.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now slidegen slidegen-celery slidegen-celery-site slidegen-backup.timer
cp deploy/nginx.conf /etc/nginx/sites-available/slidegen
ln -sf /etc/nginx/sites-available/slidegen /etc/nginx/sites-enabled/slidegen
nginx -t && systemctl reload nginx
certbot --nginx -d ai.farabakhshtahvieh.com
```

8. ورود به پنل `https://ai.farabakhshtahvieh.com/panel/` → «کلیدها» → ثبت کلیدهای LLM و Tavily و Firecrawl → «مدل‌ها و پروفایل‌ها».
