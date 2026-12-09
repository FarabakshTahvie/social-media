import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from apps.workflows import render_config
from apps.workflows.models import RenderCDN, RenderSettings

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def staff():
    u = get_user_model().objects.create_user("netadmin", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    return c


def test_clean_host_validates_and_normalizes():
    assert render_config.clean_host("https://CDN.Example.com/x") == "cdn.example.com"
    for bad in ("127.0.0.1", "localhost", "a b", "*.x.com", ""):
        with pytest.raises(ValueError):
            render_config.clean_host(bad)


def test_get_policy_falls_back_to_settings_then_reads_db(settings):
    settings.RENDER_NETWORK = "allowlist"
    settings.RENDER_ALLOWED_HOSTS = ["a.example.com"]
    assert render_config.get_policy() == ("allowlist", ("a.example.com",))

    RenderSettings.objects.create(pk=1, mode="offline")
    RenderCDN.objects.create(host="cdn.test.com", is_active=True)
    RenderCDN.objects.create(host="off.test.com", is_active=False)
    assert render_config.get_policy() == ("offline", ("cdn.test.com",))


def test_network_views_manage_mode_and_cdns(staff):
    r = staff.get("/panel/network/")
    assert r.status_code == 200

    staff.post("/panel/network/add/", {"host": "https://CDN.Example.com/lib", "note": "test"}, **HX)
    c = RenderCDN.objects.get(host="cdn.example.com")
    assert c.is_active is True and c.note == "test"

    staff.post("/panel/network/toggle/", {"id": c.pk}, **HX)
    c.refresh_from_db()
    assert c.is_active is False

    staff.post("/panel/network/mode/", {"mode": "open"}, **HX)
    assert RenderSettings.objects.get(pk=1).mode == "open"

    staff.post("/panel/network/delete/", {"id": c.pk}, **HX)
    assert not RenderCDN.objects.filter(pk=c.pk).exists()
