# راه‌اندازی اولیه‌ی سرور Slidegen (`ai.farabakhshtahvieh.com`)

1. ساخت دیتابیس و کاربر در PostgreSQL:
```bash
sudo -u postgres psql -c "CREATE USER slidegen WITH PASSWORD 'CHANGE_ME';"
sudo -u postgres psql -c "CREATE DATABASE slidegen OWNER slidegen;"
```

2. ساخت پوشه‌ها و دریافت پروژه:
```bash
install -d -o www-data -g www-data /var/www/slidegen /var/www/slidegen/{browsers,.cache,.uv,.ssh}
sudo -u www-data -H git clone https://github.com/FarabakshTahvie/social-media.git /var/www/slidegen/app
```

3. نصب `uv` و Python 3.13 و وابستگی‌ها:
```bash
curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
UV_PYTHON_INSTALL_DIR=/var/www/slidegen/.uv/python uv python install 3.13
chown -R www-data:www-data /var/www/slidegen/.uv
cd /var/www/slidegen/app
sudo -u www-data -H env HOME=/var/www/slidegen UV_CACHE_DIR=/var/www/slidegen/.cache/uv \
  UV_PYTHON_INSTALL_DIR=/var/www/slidegen/.uv/python /usr/local/bin/uv sync --frozen --no-dev
```

4. نصب وابستگی‌های سیستمی و Chromium (در سرور ایران `cdn.playwright.dev` با 403 مسدود است؛ از mirror `npmmirror` استفاده شد و `apt-get` با `NEEDRESTART_SUSPEND=1` اجرا می‌شود تا فرابخش restart نشود):
```bash
# لیست بسته‌های لازم را با dry-run بگیر و با apt-get بدون restart نصب کن:
.venv/bin/playwright install-deps --dry-run chromium
DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1 apt-get install -y --no-upgrade <packages...>
sudo -u www-data -H env HOME=/var/www/slidegen PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers \
  PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright .venv/bin/playwright install chromium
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
install -m 644 deploy/slidegen.service deploy/slidegen-celery.service deploy/slidegen-celery-site.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now slidegen slidegen-celery slidegen-celery-site
cp deploy/nginx.conf /etc/nginx/sites-available/slidegen
ln -sf /etc/nginx/sites-available/slidegen /etc/nginx/sites-enabled/slidegen
nginx -t && systemctl reload nginx
# فقط وقتی DNS مستقیم به IP سرور می‌رسد (نه پشت پروکسی ArvanCloud):
certbot --nginx -d ai.farabakhshtahvieh.com --non-interactive --agree-tos --no-eff-email -m farabakhshmashhad@gmail.com --redirect
```

> **به‌روزرسانی‌های بعدی:** `sudo /var/www/slidegen/app/deploy/update.sh` (در صورت وجود ایجنت فعال: `FORCE=1 ...`). سرویس بک‌آپ خودکار در فاز ۴۰ حذف شد.
>
> **نکته‌ی محیط سرور:** در سرور فعلی `HOME=/var/www/slidegen` و `PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers` در هر سه unit تنظیم است. `cdn.playwright.dev` روی IP سرور 403 می‌دهد، بنابراین برای نصب Chromium از `PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright` استفاده می‌شود.

8. ورود به پنل `https://ai.farabakhshtahvieh.com/panel/` → «کلیدها» → ثبت کلیدهای LLM و Tavily و Firecrawl → «مدل‌ها و پروفایل‌ها».
