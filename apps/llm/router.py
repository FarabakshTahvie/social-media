"""Profile router: model fallback + key rotation + usage logging.

generate('web_cleaner', messages) walks the profile's steps in order. Inside a step it walks
the usable keys. Every attempt is one LLMCall row.
"""

import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.llm.adapters import transcription
from apps.llm.adapters.gemini import GeminiAdapter
from apps.llm.adapters.openai_compat import OpenAICompatAdapter
from apps.llm.errors import (
    DEFAULT_COOLDOWNS,
    AllAttemptsFailed,
    BudgetExceeded,
    LLMError,
    decide_action,
)
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile
from apps.llm.types import ChatResult

ADAPTERS = {"openai_compat": OpenAICompatAdapter(), "gemini": GeminiAdapter()}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
sleep = time.sleep  # tests replace this


def scrub(text: str, *secrets: str) -> str:
    for s in secrets:
        if s and len(s) >= 8:
            text = text.replace(s, "***")
    return text


def _sticky_key_id(run_id, agent: str, step_order: int) -> int | None:
    """Key that served the last successful call for this (run/scope, agent, step)."""
    if not (run_id and agent):
        return None
    return (
        LLMCall.objects.filter(run_id=run_id, agent=agent, step_order=step_order, ok=True)
        .order_by("-id")
        .values_list("key_id", flat=True)
        .first()
    )


def _candidate_keys(step, profile, sticky_id: int | None = None) -> list[ApiKey]:
    now = timezone.now()
    explicit = list(step.stepkey_set.order_by("order").values_list("key_id", flat=True))
    qs = ApiKey.objects.filter(provider=step.model.provider).exclude(status=ApiKey.Status.DISABLED)
    if explicit:
        qs = qs.filter(pk__in=explicit)
    qs = qs.filter(Q(cooldown_until__isnull=True) | Q(cooldown_until__lte=now))
    keys = list(
        qs.annotate(
            recent=Count("calls", filter=Q(calls__created_at__gte=now - timedelta(seconds=60)))
        )
    )
    if profile.key_strategy == "smart":
        keys.sort(key=lambda k: (k.recent, k.fail_count, k.last_used_at or EPOCH))
        if sticky_id is not None:  # stay on the key that served this agent (keeps its prompt cache)
            keys.sort(key=lambda k: k.pk != sticky_id)  # stable: only moves the sticky key to front
    elif explicit:
        keys.sort(key=lambda k: explicit.index(k.pk))
    else:
        keys.sort(key=lambda k: (k.priority, k.pk))
    return keys


def usable_keys(step, profile) -> list[ApiKey]:
    """Public view of the key candidates a step would try right now (setup checklist, UI)."""
    return _candidate_keys(step, profile)


def _subst(value, effort: str):
    if isinstance(value, str):
        return value.replace("{effort}", effort)
    if isinstance(value, dict):
        return {k: _subst(v, effort) for k, v in value.items()}
    if isinstance(value, list):
        return [_subst(v, effort) for v in value]
    return value


def effort_params(model, effort: str) -> dict:
    """Free-text effort -> provider params, using the model's own template (data, not code)."""
    if not effort:
        return {}
    if effort in model.effort_overrides:
        return dict(model.effort_overrides[effort])
    return _subst(model.effort_template, effort) if model.effort_template else {}


def _merge(a: dict, b: dict) -> dict:
    """Shallow merge, except extra_body which is merged one level deeper."""
    out = {**a, **b}
    if isinstance(a.get("extra_body"), dict) and isinstance(b.get("extra_body"), dict):
        out["extra_body"] = {**a["extra_body"], **b["extra_body"]}
    return out


def _final_params(step, extra: dict | None, effort: str = "") -> dict:
    eff = effort_params(step.model, effort if effort else step.effort)
    params = _merge(_merge(step.model.default_params, eff), _merge(step.params, extra or {}))
    for blocked in step.model.blocked_params:
        params.pop(blocked, None)
    return params


def _cost(model, usage):
    if model.price_in_per_m is None or model.price_out_per_m is None:
        return None
    cached = min(
        usage.cached_tokens, usage.input_tokens
    )  # input_tokens already includes the cached part
    cached_price = (
        model.price_cached_per_m if model.price_cached_per_m is not None else model.price_in_per_m
    )
    return (
        Decimal(usage.input_tokens - cached) * model.price_in_per_m
        + Decimal(cached) * cached_price
        + Decimal(usage.output_tokens + usage.reasoning_tokens) * model.price_out_per_m
    ) / Decimal(1_000_000)


def redact(messages: list[dict]) -> list[dict]:
    """Request copy that is safe to store: no image bytes, no provider_data, capped strings."""

    def cap(s):
        return s if len(s) <= 50_000 else s[:50_000] + f"…[+{len(s) - 50_000} chars]"

    out = []
    for m in messages:
        m2 = {k: v for k, v in m.items() if k != "provider_data"}
        c = m2.get("content")
        if isinstance(c, str):
            m2["content"] = cap(c)
        elif isinstance(c, list):
            items = []
            for it in c:
                if it.get("type") == "image_url":
                    items.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"[image {len(it['image_url']['url'])} chars]"},
                        }
                    )
                elif it.get("type") == "input_audio":
                    items.append(
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": f"[audio {len(it['input_audio']['data'])} chars]",
                                "format": it["input_audio"].get("format"),
                            },
                        }
                    )
                else:
                    items.append(it)
            m2["content"] = items
        out.append(m2)
    return out


def _apply_key_effects(key: ApiKey, err: LLMError, action: str):
    key.last_error = f"{err.kind}: {err.message}"[:500]
    key.fail_count += 1
    if action == "disable_key":
        key.status = ApiKey.Status.DISABLED
    elif err.kind in DEFAULT_COOLDOWNS:
        seconds = err.retry_after or DEFAULT_COOLDOWNS[err.kind]
        key.status = ApiKey.Status.COOLDOWN
        key.cooldown_until = timezone.now() + timedelta(seconds=seconds)
    key.save()


def enforce_budget(run_id) -> None:
    """Stop BEFORE a call when the run already spent its token budget (input+output+reasoning)."""
    try:
        from apps.workflows.models import Run  # lazy: llm must not hard-depend on workflows
    except ImportError:
        return  # workflows app isn't populated until phase 4

    budget = Run.objects.filter(pk=run_id).values_list("token_budget", flat=True).first()
    if not budget:
        return
    used = (
        LLMCall.objects.filter(run_id=run_id).aggregate(
            t=Sum("input_tokens") + Sum("output_tokens") + Sum("reasoning_tokens")
        )["t"]
        or 0
    )
    if used >= budget:
        raise BudgetExceeded(f"token budget exhausted: {used} of {budget}")


def _transcription_skip(step, messages) -> str:
    """Empty string = this transcription step can serve the request; else the skip reason."""
    if not hasattr(ADAPTERS[step.model.provider.kind], "transcribe"):
        return "unsupported_api"
    audio = transcription.find_audio(messages)
    if audio is None:
        return "needs_audio"
    if transcription.upload_name(audio.fmt) is None:
        return "unsupported_audio_format"
    return ""


def _call_adapter(step, key, messages, tools, params) -> ChatResult:
    adapter = ADAPTERS[step.model.provider.kind]
    common = dict(
        provider=step.model.provider,
        api_key=key.secret,
        model=step.model,
        messages=messages,
        params=params,
        timeout=step.timeout_s,
    )
    if step.model.api == LLMModel.Api.TRANSCRIPTIONS:
        return adapter.transcribe(**common)
    return adapter.chat(tools=tools, **common)


def generate(
    profile_slug: str,
    messages: list[dict],
    *,
    tools: list[dict] | None = None,
    params: dict | None = None,
    run_id=None,
    agent: str = "",
    effort: str = "",
) -> ChatResult:
    if run_id:
        enforce_budget(run_id)
    profile = Profile.objects.get(slug=profile_slug, is_active=True)
    steps = profile.steps.select_related("model__provider").filter(
        model__is_active=True, model__provider__is_active=True
    )
    attempts: list[dict] = []
    n = 0
    safe_request = redact(messages)

    for step in steps:
        if step.model.api == LLMModel.Api.TRANSCRIPTIONS:
            why_skip = _transcription_skip(step, messages)
            if why_skip:
                attempts.append({"step": step.order, "model": step.model.slug, "skipped": why_skip})
                continue
        keys = _candidate_keys(step, profile, _sticky_key_id(run_id, agent, step.order))
        if not keys:
            attempts.append(
                {"step": step.order, "model": step.model.slug, "skipped": "no_usable_key"}
            )
            continue
        final_params = _final_params(step, params, effort)
        used_effort = effort or step.effort
        same, i = 0, 0
        while i < len(keys):
            if n >= profile.max_attempts:
                raise AllAttemptsFailed(attempts)
            key, n = keys[i], n + 1
            started = time.monotonic()
            base = dict(
                run_id=run_id,
                agent=agent,
                profile=profile.slug,
                step_order=step.order,
                model=step.model,
                key=key,
                attempt=n,
                params=final_params,
                effort=used_effort,
                request={"messages": safe_request, "tools": tools},
            )
            try:
                result = _call_adapter(step, key, messages, tools, final_params)
            except LLMError as err:
                err.message = scrub(err.message, key.secret)
                err.args = (f"{err.kind}: {err.message}",)
                action = decide_action(step.on_error, err)
                if action == "retry_same" and same >= step.max_retries_same:
                    action = "next_model"
                LLMCall.objects.create(
                    **base,
                    ok=False,
                    error_kind=err.kind,
                    http_status=err.status,
                    error_message=err.message[:2000],
                    action=action,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
                attempts.append(
                    {
                        "step": step.order,
                        "model": step.model.slug,
                        "key": key.label,
                        "kind": err.kind,
                        "status": err.status,
                        "action": action,
                    }
                )
                if action == "fail":
                    raise
                _apply_key_effects(key, err, action)
                if action == "retry_same":
                    same += 1
                    sleep(min(2**same, 10))
                    continue
                if action in ("next_key", "disable_key"):
                    i, same = i + 1, 0
                    continue
                break  # next_model
            else:
                u = result.usage
                call = LLMCall.objects.create(
                    **base,
                    ok=True,
                    input_tokens=u.input_tokens,
                    output_tokens=u.output_tokens,
                    reasoning_tokens=u.reasoning_tokens,
                    cached_tokens=u.cached_tokens,
                    cost_usd=_cost(step.model, u),
                    response=result.raw,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
                key.last_used_at = timezone.now()
                key.fail_count = 0
                if key.status == ApiKey.Status.COOLDOWN:
                    key.status = ApiKey.Status.OK
                key.save()
                result.call_id = call.pk
                return result
    raise AllAttemptsFailed(attempts)
