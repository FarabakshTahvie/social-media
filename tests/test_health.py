import asyncio
import importlib

import pytest


def test_health(client):
    r = client.get("/health/")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_root_redirects_to_panel(client):
    r = client.get("/")
    assert r.status_code == 302
    assert r.headers["Location"] == "/panel/"


def test_static_files_served_in_debug_client(client, settings):
    import sys

    from django.urls import clear_url_caches

    settings.DEBUG = True
    importlib.reload(sys.modules["config.urls"])
    clear_url_caches()
    try:
        r = client.get("/static/admin/css/base.css")
        assert r.status_code == 200
        assert "text/css" in r.headers["Content-Type"]
    finally:
        settings.DEBUG = False
        importlib.reload(sys.modules["config.urls"])
        clear_url_caches()


@pytest.mark.asyncio
async def test_asgi_serves_admin_static_in_debug(settings, monkeypatch):
    import config.asgi as asgi_mod

    settings.DEBUG = True
    importlib.reload(asgi_mod)
    try:
        sent = []
        req_sent = False

        async def receive():
            nonlocal req_sent
            if not req_sent:
                req_sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            await asyncio.Event().wait()

        async def send(msg):
            sent.append(msg)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/static/admin/css/base.css",
            "raw_path": b"/static/admin/css/base.css",
            "query_string": b"",
            "headers": [(b"host", b"127.0.0.1:8000")],
        }
        task = asyncio.create_task(asgi_mod.application(scope, receive, send))
        await asyncio.sleep(0.3)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

        assert len(sent) > 0
        assert sent[0]["status"] == 200
    finally:
        settings.DEBUG = False
        importlib.reload(asgi_mod)
        # asyncio/ASGI reload can leave closed_old_connections or psycopg pool state; reset checkpointer cleanly
        from apps.workflows import runner

        runner._checkpointer = None
