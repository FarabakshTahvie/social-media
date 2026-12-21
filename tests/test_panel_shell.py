import json
import re
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.http import HttpResponse
from django.template import Context, Template
from django.test import Client

from apps.panel.htmx import toast

pytestmark = pytest.mark.django_db
TEMPLATES = Path("apps/panel/templates")
GLYPHS = re.compile("[\u2190-\u21ff\u2300-\u23ff\u2600-\u27bf\U0001f000-\U0001faff]")


def test_no_emoji_or_arrow_glyphs_in_templates():
    bad = {}
    for p in TEMPLATES.rglob("*.html"):
        found = set(GLYPHS.findall(p.read_text(encoding="utf-8")))
        if found:
            bad[p.name] = found
    assert not bad, bad


def test_vendor_assets_are_self_hosted_and_no_cdn_urls():
    html = Path(TEMPLATES / "panel/base.html").read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html, "panel base.html must not load external CDNs"
    assert "github-markdown" not in html
    assert "themes.css" not in html, "themes come from panel.css, not a second stylesheet"
    for asset in [
        "panel/vendor/vazirmatn.css",
        "panel/vendor/daisyui.css",
        "panel/vendor/hljs/github.min.css",
        "panel/vendor/hljs/github-dark.min.css",
        "panel/vendor/tailwindcss-browser.js",
        "panel/vendor/htmx.min.js",
        "panel/vendor/marked.umd.js",
        "panel/vendor/purify.min.js",
        "panel/vendor/highlight.min.js",
        "panel/vendor/lucide.min.js",
    ]:
        assert asset in html
        assert finders.find(asset), f"missing static vendor file: {asset}"
    for weight in ["Thin", "ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold", "Black"]:
        assert finders.find(f"panel/vendor/fonts/webfonts/Vazirmatn-{weight}.woff2")


def test_shell_renders_nav_and_theme():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    html = c.get("/panel/keys/").content.decode()
    for needle in [
        "/static/panel/panel.css",
        "/static/panel/panel.js",
        'data-lucide="key-round"',
        "toast-slot",
        "htmx-config",
        "data-theme-toggle",
        "drawer-side",
    ]:
        assert needle in html


def test_nav_marks_the_current_page():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    html = c.get("/panel/usage/").content.decode()
    nav = html.split('href="/panel/usage/"')[0].rsplit("nav-item", 1)[1]
    assert "is-active" in nav


def test_static_assets_are_found_by_the_apps_finder():
    assert finders.find("panel/panel.css")
    assert finders.find("panel/panel.js")


def test_icon_tag_and_status_filters():
    out = Template('{% load panel_extras %}{% icon "wrench" "size-5" %}').render(Context())
    assert out == '<i data-lucide="wrench" class="size-5" aria-hidden="true"></i>'
    out = Template('{% load panel_extras %}{% icon "pause" %}').render(Context())
    assert 'class="size-4"' in out
    assert (
        Template("{% load panel_extras %}{{ s|status_fa }}").render(Context({"s": "waiting_input"}))
        == "منتظر تایید شما"
    )
    assert (
        Template("{% load panel_extras %}{{ s|slide_status_fa }}").render(
            Context({"s": "needs_attention"})
        )
        == "نیاز به بررسی"
    )
    # unknown values pass through untouched instead of disappearing
    assert (
        Template("{% load panel_extras %}{{ s|status_fa }}").render(Context({"s": "weird"}))
        == "weird"
    )


def test_status_partial_renders_a_dot_chip():
    out = Template('{% load panel_extras %}{% include "panel/_status.html" %}').render(
        Context({"s": "running"})
    )
    assert 'class="chip"' in out and 'data-s="running"' in out and "در حال اجرا" in out


def test_toast_header_is_ascii_json():
    resp = toast(HttpResponse("x"), "ذخیره شد", "success")
    raw = resp["HX-Trigger"]
    assert raw.isascii(), "HTTP headers are latin-1; Persian must be \\uXXXX escaped"
    assert json.loads(raw) == {"toast": {"kind": "success", "text": "ذخیره شد"}}


def test_key_forms_render_persian_placeholders():
    from apps.panel.forms import ApiKeyForm, ServiceKeyForm

    for form, name in ((ApiKeyForm(), "provider"), (ServiceKeyForm(), "service")):
        html = str(form[name])
        assert "انتخاب کنید" in html and "Select an option" not in html
