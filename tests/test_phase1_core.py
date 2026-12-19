import pytest
from django.core.management import call_command
from django.db import connection

from apps.llm.models import ApiKey, LLMModel, Profile, ProfileStep, Provider

pytestmark = pytest.mark.django_db


def test_secret_is_encrypted_at_rest_and_masked():
    p = Provider.objects.create(slug="x", name="x", kind="gemini")
    k = ApiKey.objects.create(provider=p, label="k", secret="AIzaSECRET123456")
    with connection.cursor() as cur:
        cur.execute("select secret from llm_apikey where id=%s", [k.pk])
        raw = cur.fetchone()[0]
    assert "SECRET" not in raw and raw != "AIzaSECRET123456"
    reloaded = ApiKey.objects.get(pk=k.pk)
    assert reloaded.secret == "AIzaSECRET123456" and reloaded.masked == "AIza…56"


def test_seed_is_idempotent_and_never_creates_keys():
    call_command("seed_models")
    counts = (
        Provider.objects.count(),
        LLMModel.objects.count(),
        Profile.objects.count(),
        ProfileStep.objects.count(),
    )
    call_command("seed_models")
    assert counts == (
        Provider.objects.count(),
        LLMModel.objects.count(),
        Profile.objects.count(),
        ProfileStep.objects.count(),
    )
    assert ApiKey.objects.count() == 0


def test_seed_keeps_user_edits_unless_forced():
    call_command("seed_models")
    LLMModel.objects.filter(slug="deepseek-flash").update(model_id="my-custom-id")
    Provider.objects.filter(slug="claude").update(base_url="https://my-proxy.example/v1")
    call_command("seed_models")
    assert LLMModel.objects.get(slug="deepseek-flash").model_id == "my-custom-id"
    assert Provider.objects.get(slug="claude").base_url == "https://my-proxy.example/v1"
    call_command("seed_models", "--force")
    assert LLMModel.objects.get(slug="deepseek-flash").model_id == "gapgpt/deepseek-v4.1-flash-1017"
    assert Provider.objects.get(slug="claude").base_url == "https://api.gapgpt.ir/v1"


def test_seeded_profiles_match_the_plan():
    call_command("seed_models")
    steps = list(
        Profile.objects.get(slug="web_cleaner").steps.values_list("model__slug", flat=True)
    )
    assert steps == ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite", "deepseek-flash"]
    assert list(
        Profile.objects.get(slug="transcript").steps.values_list("model__slug", flat=True)
    ) == ["whisper-1", "gemini-3-5-flash-lite"]
    ds = LLMModel.objects.get(slug="deepseek-flash")
    assert ds.model_id == "gapgpt/deepseek-v4.1-flash-1017"
    assert ds.supports_vision is True
    assert str(ds.price_in_per_m) == "0.1500" and str(ds.price_out_per_m) == "0.6000"
