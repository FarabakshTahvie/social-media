# فاز ۰ — محیط پروژه و وابستگی‌ها (uv)

**هدف:** پروژه‌ی Django که با uv نصب می‌شود، به Postgres وصل است و `check`، `pytest`، `ruff` و `doctor` را بدون خطا رد می‌کند.
**پیش‌نیاز:** uv، Docker + Compose، git.
**ورودی/خروجی:** پوشه‌ی خالی ← پروژه‌ی اجراشدنی با پنل خالی و `/health/`.

## وظایف
### ۰.۱ ساخت پروژه با uv
`mkdir slidegen && cd slidegen`، `git init`، `uv init --bare --python 3.13`، `uv python pin 3.13`. `--bare` فقط `pyproject.toml` می‌سازد، نه اسکلت کامل.

### ۰.۲ نصب وابستگی‌ها
یک `uv add`: django>=6.1,<6.2، djangorestframework، drf-spectacular، django-environ، django-htmx، psycopg[binary,pool]، langgraph، langgraph-checkpoint-postgres، openai، google-genai، tavily-python، firecrawl-py، cryptography، httpx، pydantic، pillow، playwright، uvicorn[standard]؛ و `uv add --dev ruff pytest pytest-django pytest-asyncio`.

نسخه‌های ۲۹ نوامبر ۲۰۲۶: Django 6.1.3، DRF 3.18.3، django-htmx 1.29.0، psycopg 3.3.9، langgraph 1.2.24، langgraph-checkpoint-postgres 3.2.1، openai 3.60.0، google-genai 3.6.1، tavily-python 0.8.5، firecrawl-py 4.59.0، cryptography 50.0.2، pydantic 2.14.4، pillow 13، playwright 1.65، uvicorn 0.55، ruff 0.17.6، pytest 9.2، pytest-django 4.14، pytest-asyncio 1.5. `uv.lock` را commit کن.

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
`uv run django-admin startproject config .`؛ پوشه‌های `apps`، `templates`، `tests` و `apps/__init__.py`. پنج اپ `core`، `llm`، `services`، `workflows`، `panel` با `startapp` داخل `apps/`؛ `apps.py` هر اپ کلاس `Config` با `name = "apps.<نام>"` و `label = "<نام>"` — چون اپ زیر `apps/` است `name` پیشوند می‌گیرد و `label` کوتاه می‌ماند و در `INSTALLED_APPS` و مسیر migration دیده می‌شود.

### ۰.۴ فایل‌های محیطی
`.env.example`: `DJANGO_SECRET_KEY`، `DJANGO_DEBUG`، `DJANGO_ALLOWED_HOSTS`، `DATABASE_URL` (`postgres://slidegen:***@127.0.0.1:5432/slidegen`)، `FIELD_ENCRYPTION_KEY` خالی، `LANGGRAPH_CHECKPOINT_URL` (همان DATABASE_URL)، `LANGGRAPH_CHECKPOINTER=postgres` با کامنت «memory برای تست‌ها».

کلید رمزنگاری با `uv run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'` ساخته و در `.env` (کپی `.env.example`) می‌نشیند؛ گم شدنش کلیدهای ذخیره‌شده را ناخوانا می‌کند، پس پشتیبان لازم است. `.gitignore`: `.venv/`، `__pycache__/`، `.env`، `*.sqlite3`، `test_db.sqlite3*`، `media/`، `staticfiles/`، `.pytest_cache/`، `.ruff_cache/`.

### ۰.۵ تنظیمات Django (`config/settings.py`)
`environ` با `Env(DJANGO_DEBUG=(bool, False))` و `read_env(BASE_DIR / ".env")`؛ `SECRET_KEY`/`DEBUG`/`ALLOWED_HOSTS` از `DJANGO_*` (پیش‌فرض‌ها: `False` و `127.0.0.1,localhost`). `INSTALLED_APPS` = شش اپ Django + `rest_framework`، `drf_spectacular`، `django_htmx`، پنج اپ پروژه؛ `HtmxMiddleware` آخر `MIDDLEWARE`؛ `TEMPLATES["DIRS"] = [BASE_DIR / "templates"]`.

`DATABASES` از `env.db("DATABASE_URL")`؛ روی sqlite3 (فقط تست سریع) `timeout: 30`، `transaction_mode: "IMMEDIATE"`، `init_command: "PRAGMA journal_mode=WAL;"` و `TEST.NAME = test_db.sqlite3` — نوشتن موازی گره‌ها در حافظه‌ی مشترک «table is locked» می‌دهد. `LANGUAGE_CODE = "fa"`، `TIME_ZONE = "Asia/Tehran"`؛ `FIELD_ENCRYPTION_KEY` (پیش‌فرض `""`)، `LANGGRAPH_CHECKPOINT_URL` (پیش‌فرض DATABASE_URL)، `LANGGRAPH_CHECKPOINTER` (`postgres`|`memory`، پیش‌فرض `postgres`)، `MEDIA_ROOT = BASE_DIR / "media"` با workspace `media/jobs/<run_id>/`.

`RENDER_NETWORK` پیش‌فرض `allowlist` (`offline`|`open` هم مجاز)؛ `RENDER_ALLOWED_HOSTS` = `cdn.jsdelivr.net`، `cdnjs.cloudflare.com`، `fonts.googleapis.com`، `fonts.gstatic.com`؛ `RENDER_CACHE_DIR = MEDIA_ROOT / "render-cache"` برای کش CDNها. `REST_FRAMEWORK` با `drf_spectacular.openapi.AutoSchema`، `SessionAuthentication`، `IsAdminUser`؛ `SPECTACULAR_SETTINGS` TITLE «Slidegen API»، VERSION «0.1.0».

پیش‌فرض دسترسی `IsAdminUser` است: بدون لاگین ادمین هیچ endpointی باز نیست.

### ۰.۶ آدرس‌ها، تست، lint
**`config/urls.py`**: `admin/`، `health/` (ویو تابعی `health` → `{"status": "ok"}`) و `panel/` با `include("apps.panel.urls")` — این فاز یا حذف می‌شود یا `apps/panel/urls.py` با `urlpatterns = []` می‌گیرد.

**`pytest.ini`**: `DJANGO_SETTINGS_MODULE = config.settings`، `python_files = tests.py test_*.py`، `asyncio_mode = auto`، `asyncio_default_fixture_loop_scope = function`. **`tests/conftest.py`**: fixture با `autouse=True` به نام `_enc_key` که `FIELD_ENCRYPTION_KEY` را با کلید تازه‌ی Fernet پر می‌کند؛ بدون آن تست مدل‌های رمزنگاری‌شده بالا نمی‌آید. **`tests/test_health.py`**: `test_health` — `client.get("/health/")` باید ۲۰۰ و `{"status": "ok"}` بدهد.

`pyproject.toml`: `[tool.ruff]` با `line-length = 100`، `target-version = "py313"`، `extend-exclude = ["migrations"]`؛ `[tool.ruff.lint]` با `select = ["E","F","I","UP","B","DJ"]` و `ignore = ["E501","DJ008"]` (formatter خطوط را می‌شکند؛ `__str__` برای مدل لاگ اختیاری است).

### ۰.۷ Postgres و Makefile
**`compose.yaml`**: سرویس `db` از `postgres:17`، `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` همه `slidegen`، پورت `5432:5432`، ولوم `pgdata` روی `/var/lib/postgresql/data`، healthcheck `pg_isready -U slidegen` با `interval: 5s` و `retries: 10`.

**`Makefile`** با `.PHONY: up down run migrate test lint`: `up` → `docker compose up -d db`، `down` → `docker compose down`، `migrate` → `uv run python manage.py migrate`، `run` → `uv run uvicorn config.asgi:application --reload --port 8000`، `test` → `uv run pytest -q`، `lint` → `uv run ruff check . --fix && uv run ruff format .`. جلوی دستورها باید Tab باشد نه فاصله؛ وگرنه «missing separator».

### ۰.۸ دستور `doctor`
بعد از هر نصب یا تغییر محیط همه‌چیز را می‌سنجد. `management/` و `commands/` هرکدام `__init__.py` خالی لازم دارند.

**`apps/core/management/commands/doctor.py`** — کلاس `Command` با `PACKAGES` یازده ماژول (`django`، `rest_framework`، `langgraph`، `langgraph.checkpoint.postgres`، `openai`، `google.genai`، `tavily`، `firecrawl`، `cryptography`، `psycopg`، `pydantic`). `run_check(label, fn)` هر بررسی را در try/except می‌گیرد و `OK    <label> <detail>` یا `FAIL  <label>: <exc>` چاپ می‌کند؛ `handle` نتایج را جمع می‌کند و با هر False `SystemExit(1)` می‌دهد. `check_fernet` کلید خالی را با `ValueError("empty — generate one (see .env.example)")` رد می‌کند و وگرنه round-trip روی `b"ping"` می‌زند؛ `check_db` نسخه را از `select version()` تا اولین ویرگول برمی‌گرداند؛ `check_checkpointer` با `PostgresSaver.from_conn_string(settings.LANGGRAPH_CHECKPOINT_URL)` و `setup()` اتصال و ساخت جدول‌ها را می‌سنجد.

نام متد `run_check` عمداً `check` نیست: `BaseCommand` خودش متدی به نام `check` دارد.

## معیار پذیرش
`make up`، `uv run python manage.py migrate`، `uv run python manage.py createsuperuser`، `uv run python manage.py check` (بدون issue)، `make lint && make test`، `uv run python manage.py doctor` (همه OK، از جمله database و langgraph checkpointer)، `make run` (باز شدن `/admin/` و `/health/`).
- [ ] `uv sync` روی کلون تازه بدون خطا
- [ ] `doctor`: ۱۱ خط import + `FIELD_ENCRYPTION_KEY` + `database` + `langgraph checkpointer` همه OK
- [ ] `.env` در git نیست و `uv.lock` هست

**روی ماشین خودت:** اتصال Postgres و `PostgresSaver.setup()` (بخش آخر `doctor`) فقط با Postgres واقعی تست می‌شود.
