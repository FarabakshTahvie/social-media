# فاز ۰ — محیط پروژه و وابستگی‌ها (uv)

**هدف:** پروژه‌ی Django که با uv نصب می‌شود، به Postgres وصل است و `check`، `pytest`، `ruff` و `doctor` را بدون خطا رد می‌کند.
**پیش‌نیاز:** uv، Docker + Compose، git.
**ورودی/خروجی:** پوشه‌ی خالی ← پروژه‌ی اجراشدنی با پنل خالی و `/health/`.

## وظایف
### ۰.۱ ساخت پروژه با uv
```bash
mkdir slidegen && cd slidegen
git init
uv init --bare --python 3.13
uv python pin 3.13
```
`--bare` فقط `pyproject.toml` می‌سازد.

### ۰.۲ نصب وابستگی‌ها
```bash
uv add 'django>=6.1,<6.2' djangorestframework drf-spectacular django-environ django-htmx \
  'psycopg[binary,pool]' langgraph langgraph-checkpoint-postgres \
  openai google-genai tavily-python firecrawl-py \
  cryptography httpx pydantic pillow playwright 'uvicorn[standard]'
uv add --dev ruff pytest pytest-django pytest-asyncio
```
نسخه‌های نصب‌شده در ۲۹ نوامبر ۲۰۲۶: Django 6.1.3، DRF 3.18.3، django-htmx 1.29.0، psycopg 3.3.9، langgraph 1.2.24، langgraph-checkpoint-postgres 3.2.1، openai 3.60.0، google-genai 3.6.1، tavily-python 0.8.5، firecrawl-py 4.59.0، cryptography 50.0.2، pydantic 2.14.4، pillow 13، playwright 1.65، uvicorn 0.55، ruff 0.17.6، pytest 9.2، pytest-django 4.14، pytest-asyncio 1.5. `uv.lock` را commit کن.

| بسته | چرا |
| --- | --- |
| psycopg با pool | اتصال Postgres؛ `PostgresSaver` به pool نیاز دارد |
| django-htmx | `request.htmx` و middleware |
| openai | Claude و DeepSeek با `base_url` دلخواه |
| google-genai | Gemini با کلید AI Studio |
| pillow | پردازش تصویر دانلودشده و contact sheet |
| playwright | رندر اسلاید (Chromium در فاز ۸ نصب می‌شود) |
| uvicorn | سرور ASGI |

### ۰.۳ ساختار و اپ‌ها
```bash
uv run django-admin startproject config .
mkdir -p apps templates tests && touch apps/__init__.py

for a in core llm services workflows panel; do
  mkdir -p apps/$a
  uv run python manage.py startapp $a apps/$a
  cat > apps/$a/apps.py <<EOT
from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.$a"
    label = "$a"
EOT
done
```
اپ‌ها داخل `apps/` هستند، پس `name` باید `apps.<نام>` باشد و `label` کوتاه بماند.

### ۰.۴ فایل‌های محیطی
**`.env.example`**

```bash
DJANGO_SECRET_KEY=change-me
DJANGO_DEBUG=1
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DATABASE_URL=postgres://slidegen:slidegen@127.0.0.1:5432/slidegen
# python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
FIELD_ENCRYPTION_KEY=
LANGGRAPH_CHECKPOINT_URL=postgres://slidegen:slidegen@127.0.0.1:5432/slidegen
LANGGRAPH_CHECKPOINTER=postgres   # memory برای تست‌ها
```

کلید رمزنگاری را بساز و در `.env` بگذار (از `.env.example` کپی کن):
```bash
uv run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```
این کلید API keyهای ثبت‌شده را رمز می‌کند. اگر گم شود کلیدهای ذخیره‌شده خوانا نیستند؛ پشتیبان نگه دار.

`.gitignore`:
```text
.venv/
__pycache__/
.env
*.sqlite3
test_db.sqlite3*
media/
staticfiles/
.pytest_cache/
.ruff_cache/
```

### ۰.۵ تنظیمات Django (`config/settings.py`)
این تغییرها را روی فایل تولیدشده اعمال کن:
```python
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["127.0.0.1", "localhost"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "django_htmx",
    "apps.core",
    "apps.llm",
    "apps.services",
    "apps.workflows",
    "apps.panel",
]
# در MIDDLEWARE، آخرین خط را اضافه کن:
#   "django_htmx.middleware.HtmxMiddleware",
# در TEMPLATES: "DIRS": [BASE_DIR / "templates"],

DATABASES = {"default": env.db("DATABASE_URL")}
if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    # فقط برای اجرای سریع تست‌ها (Postgres مرجع است). گره‌های موازی هم‌زمان می‌نویسند؛ SQLite در
    # حافظه‌ی مشترک به‌جای صبر کردن خطای "table is locked" می‌دهد، پس فایل + WAL + timeout.
    DATABASES["default"]["OPTIONS"] = {
        "timeout": 30,
        "transaction_mode": "IMMEDIATE",
        "init_command": "PRAGMA journal_mode=WAL;",
    }
    DATABASES["default"]["TEST"] = {"NAME": BASE_DIR / "test_db.sqlite3"}

LANGUAGE_CODE = "fa"
TIME_ZONE = "Asia/Tehran"

# --- پروژه ---
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")
LANGGRAPH_CHECKPOINT_URL = env("LANGGRAPH_CHECKPOINT_URL", default=env("DATABASE_URL"))
LANGGRAPH_CHECKPOINTER = env("LANGGRAPH_CHECKPOINTER", default="postgres")  # 'postgres' | 'memory'
MEDIA_ROOT = BASE_DIR / "media"  # workspace هر اجرا: media/jobs/<run_id>/

# رندر اسلاید: offline | allowlist (پیش‌فرض) | open
RENDER_NETWORK = env("RENDER_NETWORK", default="allowlist")
RENDER_ALLOWED_HOSTS = env.list(
    "RENDER_ALLOWED_HOSTS",
    default=[
        "cdn.jsdelivr.net",
        "cdnjs.cloudflare.com",
        "fonts.googleapis.com",
        "fonts.gstatic.com",
    ],
)
RENDER_CACHE_DIR = MEDIA_ROOT / "render-cache"  # پاسخ CDNها اینجا کش می‌شود

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAdminUser"],
}
SPECTACULAR_SETTINGS = {"TITLE": "Slidegen API", "VERSION": "0.1.0"}
```
پیش‌فرض دسترسی `IsAdminUser` است: بدون لاگین ادمین هیچ endpointی باز نیست.

### ۰.۶ آدرس‌ها، تست، lint
**`config/urls.py`**

```python
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health),
    path("panel/", include("apps.panel.urls")),
]
```

در این فاز `include("apps.panel.urls")` را بردار یا یک `urls.py` خالی (`urlpatterns = []`) در `apps/panel/` بساز؛ در فاز ۳ پر می‌شود.

**`pytest.ini`**

```ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings
python_files = tests.py test_*.py
asyncio_mode = auto
asyncio_default_fixture_loop_scope = function
```

**`tests/conftest.py`**

```python
import pytest
from cryptography.fernet import Fernet


@pytest.fixture(autouse=True)
def _enc_key(settings):
    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
```

**`tests/test_health.py`**

```python
def test_health(client):
    r = client.get("/health/")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
```

به `pyproject.toml` اضافه کن:
```toml
[tool.ruff]
line-length = 100
target-version = "py313"
extend-exclude = ["migrations"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "DJ"]
ignore = ["E501", "DJ008"]  # formatter خطوط را می‌شکند؛ __str__ برای مدل‌های لاگ اختیاری است
```

### ۰.۷ Postgres و Makefile
**`compose.yaml`**

```yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_USER: slidegen
      POSTGRES_PASSWORD: slidegen
      POSTGRES_DB: slidegen
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U slidegen"]
      interval: 5s
      retries: 10
volumes:
  pgdata:
```

**`Makefile`**

```makefile
.PHONY: up down run migrate test lint
up:      ; docker compose up -d db
down:    ; docker compose down
migrate: ; uv run python manage.py migrate
run:     ; uv run uvicorn config.asgi:application --reload --port 8000
test:    ; uv run pytest -q
lint:    ; uv run ruff check . --fix && uv run ruff format .
```

(جلوی دستورهای Makefile باید Tab باشد.)

### ۰.۸ دستور `doctor`
بعد از هر نصب یا تغییر محیط، همه‌چیز را یک‌جا می‌سنجد. پوشه‌های `management/` و `commands/` هرکدام یک `__init__.py` خالی لازم دارند.

**`apps/core/management/commands/doctor.py`**

```python
"""uv run python manage.py doctor — بررسی سلامت محیط پس از نصب."""

import importlib

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

PACKAGES = [
    "django",
    "rest_framework",
    "langgraph",
    "langgraph.checkpoint.postgres",
    "openai",
    "google.genai",
    "tavily",
    "firecrawl",
    "cryptography",
    "psycopg",
    "pydantic",
]


class Command(BaseCommand):
    help = "Check imports, encryption key, database and LangGraph checkpointer."

    def run_check(self, label, fn):
        try:
            detail = fn() or ""
            self.stdout.write(self.style.SUCCESS(f"OK    {label} {detail}"))
            return True
        except Exception as exc:  # noqa: BLE001
            self.stdout.write(self.style.ERROR(f"FAIL  {label}: {exc}"))
            return False

    def handle(self, *args, **options):
        results = [
            self.run_check(f"import {p}", lambda p=p: importlib.import_module(p) and "")
            for p in PACKAGES
        ]
        results.append(self.run_check("FIELD_ENCRYPTION_KEY", self.check_fernet))
        results.append(self.run_check("database", self.check_db))
        results.append(self.run_check("langgraph checkpointer", self.check_checkpointer))
        if not all(results):
            raise SystemExit(1)

    @staticmethod
    def try_import(name):
        importlib.import_module(name)

    def check_fernet(self):
        key = settings.FIELD_ENCRYPTION_KEY
        if not key:
            raise ValueError("empty — generate one (see .env.example)")
        f = Fernet(key.encode())
        assert f.decrypt(f.encrypt(b"ping")) == b"ping"

    def check_db(self):
        with connection.cursor() as cur:
            cur.execute("select version()")
            return cur.fetchone()[0].split(",")[0]

    def check_checkpointer(self):
        from langgraph.checkpoint.postgres import PostgresSaver

        with PostgresSaver.from_conn_string(settings.LANGGRAPH_CHECKPOINT_URL) as saver:
            saver.setup()
```

نام متد `run_check` عمداً `check` نیست: `BaseCommand` خودش متدی به نام `check` دارد.

## معیار پذیرش
```bash
make up
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py check          # بدون issue
make lint && make test
uv run python manage.py doctor         # همه OK، از جمله database و langgraph checkpointer
make run                               # /admin/ و /health/ باز می‌شوند
```
- [ ] `uv sync` روی کلون تازه بدون خطا
- [ ] `doctor`: ۱۱ خط import + `FIELD_ENCRYPTION_KEY` + `database` + `langgraph checkpointer` همه OK
- [ ] `.env` در git نیست و `uv.lock` هست

**روی ماشین خودت:** اتصال Postgres و `PostgresSaver.setup()` (بخش آخر `doctor`) فقط با Postgres واقعی تست می‌شود.
