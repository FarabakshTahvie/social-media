from pathlib import Path

import pytest
from django.urls import reverse

from apps.workflows.models import Run

STATIC = Path(__file__).resolve().parent.parent / "apps" / "panel" / "static" / "panel"


@pytest.fixture
def staff_client(client, django_user_model):
    u = django_user_model.objects.create_user(
        "owner", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client


def test_only_settle_writes_the_flow_scroll_position():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert "stick" not in js  # the old at-bottom guess is gone
    assert js.count("scrollTop = ") + js.count("scrollTop += ") == 2
    settle = js.split("function settle()")[1].split("function onFlowScroll")[0]
    assert settle.count("scrollTop = ") + settle.count("scrollTop += ") == 2


def test_css_turns_browser_anchoring_off_and_hides_the_button_by_default():
    css = (STATIC / "panel.css").read_text(encoding="utf-8")
    assert "overflow-anchor: none" in css
    assert ".ws-jump[hidden]" in css


@pytest.mark.django_db
def test_run_page_has_a_hidden_jump_button_inside_the_scroll_wrapper(
    staff_client, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, output={})
    html = staff_client.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert 'class="ws-scrollwrap"' in html
    button = html.split('id="jump-bottom"')[1].split(">")[0]
    assert " hidden" in button and "aria-label=" in button
    assert 'data-lucide="arrow-down"' in html
