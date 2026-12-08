import pytest
from django.core.management import call_command

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.models import ApiKey, LLMCall, Profile, Provider
from apps.llm.types import ChatResult, Usage

pytestmark = pytest.mark.django_db


class Scripted:
    """Fake adapter: outcomes keyed by (model_id, key_label) -> list consumed in order."""

    def __init__(self, script):
        self.script, self.calls = script, []

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout):
        # Fernet is non-deterministic: you can never filter(secret=...) in SQL
        label = next(
            k.label for k in ApiKey.objects.filter(provider=provider) if k.secret == api_key
        )
        self.calls.append((model.model_id, label, dict(params)))
        outcome = self.script[(model.model_id, label)].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ChatResult(text=outcome, usage=Usage(input_tokens=10, output_tokens=5))


@pytest.fixture
def setup(monkeypatch):
    call_command("seed_models")
    monkeypatch.setattr(router, "sleep", lambda s: None)
    g = Provider.objects.get(slug="gemini")
    d = Provider.objects.get(slug="deepseek")
    for label, prio in [("g1", 1), ("g2", 2)]:
        ApiKey.objects.create(provider=g, label=label, secret=f"secret-{label}", priority=prio)
    ApiKey.objects.create(provider=d, label="d1", secret="secret-d1")
    Profile.objects.filter(slug="web_cleaner").update(key_strategy="ordered")

    def install(script):
        fake = Scripted(script)
        monkeypatch.setitem(router.ADAPTERS, "gemini", fake)
        monkeypatch.setitem(router.ADAPTERS, "openai_compat", fake)
        return fake

    return install


M35, M31, DS = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gapgpt/deepseek-v4.1-flash-1017"


def test_rate_limit_rotates_key_and_sets_cooldown(setup):
    fake = setup(
        {
            (M35, "g1"): [LLMError("rate_limit", "slow", status=429, retry_after=9)],
            (M35, "g2"): ["ok"],
        }
    )
    r = router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert r.text == "ok"
    assert [c[:2] for c in fake.calls] == [(M35, "g1"), (M35, "g2")]
    g1 = ApiKey.objects.get(label="g1")
    assert g1.status == "cooldown" and g1.cooldown_until is not None
    assert LLMCall.objects.filter(ok=False, error_kind="rate_limit", action="next_key").count() == 1


def test_503_goes_to_next_model(setup):
    fake = setup(
        {(M35, "g1"): [LLMError("overloaded", "busy", status=503)], (M31, "g1"): ["from-31"]}
    )
    r = router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert r.text == "from-31"
    assert [c[0] for c in fake.calls] == [M35, M31]


def test_per_step_override_beats_default(setup):
    # default for 429 is next_key; override says next_model
    step = Profile.objects.get(slug="web_cleaner").steps.get(order=1)
    step.on_error = {"429": "next_model"}
    step.save()
    fake = setup(
        {(M35, "g1"): [LLMError("rate_limit", "x", status=429)], (M31, "g2"): ["ok"]}
    )  # g1 is cooling down, so g2 serves the next model
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert [c[0] for c in fake.calls] == [M35, M31]


def test_server_error_retries_same_then_next_model(setup):
    fake = setup({(M35, "g1"): [LLMError("server", "x", status=500)] * 2, (M31, "g1"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert [c[:2] for c in fake.calls] == [(M35, "g1"), (M35, "g1"), (M31, "g1")]


def test_auth_disables_key(setup):
    setup({(M35, "g1"): [LLMError("auth", "bad key", status=401)], (M35, "g2"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert ApiKey.objects.get(label="g1").status == "disabled"


def test_bad_request_fails_fast(setup):
    setup({(M35, "g1"): [LLMError("bad_request", "nope", status=400)]})
    with pytest.raises(LLMError):
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert LLMCall.objects.count() == 1


def test_step_without_keys_is_skipped_and_all_fail_raises(setup):
    ApiKey.objects.filter(provider__slug="gemini").update(status="disabled")
    fake = setup({(DS, "d1"): [LLMError("overloaded", "x", status=503)]})
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert any(a.get("skipped") == "no_usable_key" for a in e.value.attempts)
    assert [c[0] for c in fake.calls] == [DS]


def test_blocked_params_are_stripped_and_tokens_logged(setup):
    fake = setup({(M35, "g1"): ["ok"]})
    router.generate(
        "web_cleaner",
        [{"role": "user", "content": "hi"}],
        params={"temperature": 0.2, "max_tokens": 100},
        run_id=None,
        agent="t",
    )
    assert fake.calls[0][2] == {"max_tokens": 100}  # temperature blocked for 3.5
    c = LLMCall.objects.get()
    assert (c.input_tokens, c.output_tokens, c.ok, c.agent) == (10, 5, True, "t")


def test_smart_strategy_prefers_least_recently_used(setup):
    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup({(M35, "g1"): ["a", "a"], (M35, "g2"): ["b", "b"]})
    for _ in range(2):
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert {c[1] for c in fake.calls} == {"g1", "g2"}  # alternated, not always g1


def test_secret_is_encrypted_at_rest():
    from django.db import connection

    p = Provider.objects.create(slug="x", name="x", kind="gemini")
    k = ApiKey.objects.create(provider=p, label="k", secret="AIzaSECRET123456")
    with connection.cursor() as cur:
        cur.execute("select secret from llm_apikey where id=%s", [k.pk])
        raw = cur.fetchone()[0]
    assert raw != "AIzaSECRET123456" and "SECRET" not in raw
    assert ApiKey.objects.get(pk=k.pk).secret == "AIzaSECRET123456"
    assert ApiKey.objects.get(pk=k.pk).masked == "AIza…56"


def test_smart_keys_are_sticky_per_run_and_agent_for_prompt_caching(setup):
    import uuid

    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup({(M35, "g1"): ["a"] * 6, (M35, "g2"): ["b"] * 6})
    run = uuid.uuid4()
    msgs = [{"role": "user", "content": "hi"}]
    for _ in range(4):
        router.generate("web_cleaner", msgs, run_id=run, agent="builder:s1")
    assert (
        len({c[1] for c in fake.calls}) == 1
    )  # one key for the whole loop => its cache keeps hitting
    first = fake.calls[0][1]
    router.generate("web_cleaner", msgs, run_id=run, agent="builder:s2")
    assert fake.calls[-1][1] != first  # a different agent is spread to the least-used key


def test_sticky_key_is_dropped_when_it_goes_into_cooldown(setup):
    import uuid

    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup(
        {(M35, "g1"): ["a", LLMError("rate_limit", "x", status=429)], (M35, "g2"): ["b"] * 3}
    )
    run = uuid.uuid4()
    msgs = [{"role": "user", "content": "hi"}]
    router.generate("web_cleaner", msgs, run_id=run, agent="x")
    stuck = fake.calls[0][1]
    router.generate("web_cleaner", msgs, run_id=run, agent="x")  # sticky key rate-limits -> rotates
    assert fake.calls[-1][1] != stuck
    router.generate("web_cleaner", msgs, run_id=run, agent="x")
    assert fake.calls[-1][1] == fake.calls[-2][1]  # and sticks to the new one


# ------------------------------------------------------------------ reasoning effort
def _step(slug, effort=""):
    from apps.llm.models import ProfileStep

    step = ProfileStep.objects.filter(model__slug=slug).first()
    step.effort = effort
    step.save()
    return ProfileStep.objects.select_related("model").get(pk=step.pk)


def test_effort_is_free_text_and_translated_per_model_template(setup):
    call_command("seed_models")
    g = _step("gemini-3-5-flash-lite", "high")
    assert router._final_params(g, None) == {"thinking_level": "high"}
    # any text is accepted: xhigh / max are just strings that the model's template carries through
    assert router._final_params(_step("claude-haiku-5-5", "xhigh"), None) == {
        "reasoning_effort": "xhigh"
    }
    ds = _step("deepseek-flash", "max")
    assert router._final_params(ds, None) == {
        "reasoning_effort": "max",
        "extra_body": {"thinking": {"type": "enabled"}},
    }
    # a value-specific override (DeepSeek 'none' = thinking off) replaces the template
    off = _step("deepseek-flash", "none")
    assert router._final_params(off, None) == {"extra_body": {"thinking": {"type": "disabled"}}}


def test_empty_effort_sends_nothing_and_unknown_knob_is_ignored(setup):
    call_command("seed_models")
    assert router._final_params(_step("gemini-3-5-flash-lite", ""), None) == {}
    step = _step("gemini-3-1-flash-lite", "high")
    step.model.effort_template = {}
    assert (
        router._final_params(step, None) == {}
    )  # model without a template: effort is ignored, not an error


def test_explicit_params_and_per_call_effort_win_and_extra_body_merges(setup):
    call_command("seed_models")
    ds = _step("deepseek-flash", "high")
    merged = router._final_params(ds, {"extra_body": {"foo": 1}, "max_tokens": 50}, effort="max")
    assert merged["reasoning_effort"] == "max" and merged["max_tokens"] == 50
    assert merged["extra_body"] == {"thinking": {"type": "enabled"}, "foo": 1}
    g = _step("gemini-3-5-flash-lite", "low")
    assert router._final_params(g, {"temperature": 0.3}) == {
        "thinking_level": "low"
    }  # blocked param stripped


def test_effort_reaches_the_adapter_and_is_logged(setup):
    p = Profile.objects.get(slug="web_cleaner")
    s = p.steps.get(order=1)
    s.effort = "high"
    s.save()
    fake = setup({(M35, "g1"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert fake.calls[0][2] == {"thinking_level": "high"}
    assert LLMCall.objects.get().effort == "high"
