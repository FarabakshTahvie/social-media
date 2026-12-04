import pytest

from apps.services.keys import NoKeyAvailable, ServiceError, with_service_key
from apps.services.models import ServiceKey

pytestmark = pytest.mark.django_db


def test_rotation_and_cooldown():
    ServiceKey.objects.create(service="firecrawl", label="a", secret="sa", priority=1)
    ServiceKey.objects.create(service="firecrawl", label="b", secret="sb", priority=2)
    used = []

    def fn(secret):
        used.append(secret)
        if secret == "sa":
            raise ServiceError("quota", "credits exhausted")
        return "ok"

    assert with_service_key("firecrawl", fn) == "ok"
    assert used == ["sa", "sb"]
    assert ServiceKey.objects.get(label="a").status == "cooldown"
    used.clear()
    assert with_service_key("firecrawl", fn) == "ok"
    assert used == ["sb"]  # a is cooling down


def test_no_key_and_bad_request_passthrough():
    with pytest.raises(NoKeyAvailable):
        with_service_key("tavily", lambda s: 1)
    ServiceKey.objects.create(service="tavily", label="t", secret="st")
    with pytest.raises(ServiceError):
        with_service_key(
            "tavily", lambda s: (_ for _ in ()).throw(ServiceError("bad_request", "x"))
        )
