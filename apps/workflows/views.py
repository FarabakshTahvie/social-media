"""HTTP entry points of the workflows app that are not panel pages."""

import hmac
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError
from apps.workflows.guards import failure_text, safe_error
from apps.workflows.transcript import FORMATS, MAX_INLINE_BYTES, transcribe_audio

LANG = re.compile(r"^[a-z]{2,3}$")


def _authorized(request) -> bool:
    sent = request.headers.get("Authorization", "")
    if not sent.startswith("Bearer "):
        return False
    return hmac.compare_digest(sent[7:].strip().encode(), settings.TRANSCRIBE_API_TOKEN.encode())


@csrf_exempt
@require_POST
def transcribe_api(request):
    """POST /api/transcribe/  (multipart: file, optional language) -> {language, text, segments}.

    For other projects on this server. Authorization: Bearer <TRANSCRIBE_API_TOKEN>. Runs the same
    transcribe_audio as the panel (profile `transcript`: Gemini and/or Whisper), synchronously.
    """
    if not settings.TRANSCRIBE_API_TOKEN:
        raise Http404
    if not _authorized(request):
        return JsonResponse({"error": "unauthorized"}, status=401)
    f = request.FILES.get("file")
    if f is None:
        return JsonResponse({"error": "multipart field 'file' is required"}, status=400)
    ext = Path(f.name).suffix.lower()
    if ext not in FORMATS:
        return JsonResponse(
            {"error": f"unsupported audio type; use one of {sorted(FORMATS)}"}, status=400
        )
    if f.size > MAX_INLINE_BYTES:
        return JsonResponse({"error": "audio is larger than 18 MB"}, status=413)
    language = (request.POST.get("language") or "fa").strip().lower()
    if not LANG.match(language):
        return JsonResponse(
            {"error": "language must be a 2-3 letter code like fa or en"}, status=400
        )

    tmp_dir = Path(settings.MEDIA_ROOT) / "transcribe-tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"{uuid.uuid4().hex}{ext}"
    try:
        with open(tmp, "wb") as out:
            for chunk in f.chunks():
                out.write(chunk)
        doc = transcribe_audio(tmp, language_hint=language)
    except (AllAttemptsFailed, LLMError, StructuredOutputError) as exc:
        failure_text(exc, "transcribe api")  # scrubbed traceback in the server console
        return JsonResponse(
            {"error": "transcription failed", "detail": safe_error(exc)}, status=502
        )
    finally:
        tmp.unlink(missing_ok=True)
    return JsonResponse(
        {
            "language": doc.language,
            "text": doc.text,
            "segments": [s.model_dump() for s in doc.segments],
        },
        json_dumps_params={"ensure_ascii": False},
    )
