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
    "celery",
    "redis",
    "trafilatura",
    "rapidfuzz",
    "phonenumbers",
    "markdown_it",
    "mdit_py_plugins",
    "jinja2",
    "pygments",
    "pypdfium2",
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
        try:
            self.check_redis()
            self.stdout.write(self.style.SUCCESS("OK    redis"))
        except Exception as exc:  # noqa: BLE001
            self.stdout.write(self.style.WARNING(f"WARN  redis: {exc}"))
        from apps.panel.setup import setup_status

        try:
            checks = setup_status()
        except Exception as exc:  # noqa: BLE001
            self.stdout.write(self.style.ERROR(f"FAIL  setup: {exc}"))
            results.append(False)
        else:
            for c in checks:
                label = f"setup: {c.label}"
                if c.ok:
                    self.stdout.write(self.style.SUCCESS(f"OK    {label}"))
                elif c.blocks_run:
                    self.stdout.write(self.style.ERROR(f"FAIL  {label} — {c.hint}"))
                    results.append(False)
                else:
                    self.stdout.write(self.style.WARNING(f"WARN  {label} — {c.hint}"))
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

    def check_redis(self):
        import redis

        redis.Redis.from_url(settings.REDIS_URL).ping()
