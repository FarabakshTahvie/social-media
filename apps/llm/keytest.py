from apps.llm import router
from apps.llm.adapters import transcription
from apps.llm.errors import LLMError
from apps.llm.models import LLMModel


def test_key(key) -> dict:
    """One tiny real call with THIS key on the provider's first active model."""
    model = key.provider.models.filter(is_active=True).first()
    if not model:
        return {"ok": False, "error": "provider has no active model"}
    adapter = router.ADAPTERS[key.provider.kind]
    try:
        if model.api == LLMModel.Api.TRANSCRIPTIONS:
            if not hasattr(adapter, "transcribe"):
                return {"ok": False, "error": "this provider kind has no transcription endpoint"}
            res = adapter.transcribe(
                provider=key.provider,
                api_key=key.secret,
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_audio",
                                "input_audio": {
                                    "data": transcription.silent_wav_b64(),
                                    "format": "wav",
                                },
                            }
                        ],
                    }
                ],
                params=dict(model.default_params),
                timeout=30,
            )
        else:
            res = adapter.chat(
                provider=key.provider,
                api_key=key.secret,
                model=model,
                messages=[{"role": "user", "content": "Reply with the single word OK"}],
                tools=None,
                params={},
                timeout=30,
            )
    except LLMError as e:
        msg = router.scrub(e.message, key.secret)
        return {"ok": False, "kind": e.kind, "status": e.status, "error": msg[:300]}
    return {
        "ok": True,
        "model": model.model_id,
        "reply": res.text[:50],
        "tokens": res.usage.input_tokens + res.usage.output_tokens,
    }
