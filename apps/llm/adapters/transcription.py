"""Helpers for transcription endpoints (POST {base_url}/audio/transcriptions, Whisper-style).

Pure functions: no Django, no network. The adapter and the router share them, so "can this request
go to a transcription model?" is answered in one place.
"""

import base64
import io
import json
import re
import wave
from dataclasses import dataclass

LANG_RE = re.compile(r"^[a-z]{2,3}$")

# `input_audio.format` (what transcript.FORMATS produces) -> extension the endpoint accepts.
# "aac" is deliberately missing: the endpoint rejects raw AAC, so such a step is skipped.
UPLOAD_EXT = {
    "mp3": "mp3",
    "wav": "wav",
    "mp4": "m4a",
    "m4a": "m4a",
    "ogg": "ogg",
    "flac": "flac",
    "webm": "webm",
    "mpeg": "mpeg",
    "mpga": "mpga",
}


@dataclass(frozen=True)
class Audio:
    b64: str
    fmt: str
    language: str = ""


def find_audio(messages: list[dict]) -> Audio | None:
    """The NEWEST `input_audio` part of the request (a transcription model is one-shot)."""
    for m in reversed(messages):
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for part in reversed(content):
            if isinstance(part, dict) and part.get("type") == "input_audio":
                a = part.get("input_audio") or {}
                if not a.get("data"):
                    continue
                lang = str(a.get("language") or "").lower()
                return Audio(
                    b64=a["data"],
                    fmt=str(a.get("format") or "mp3").lower(),
                    language=lang if LANG_RE.match(lang) else "",
                )
    return None


def upload_name(fmt: str) -> str | None:
    """File name sent in the multipart upload, or None when the endpoint cannot take this format."""
    ext = UPLOAD_EXT.get((fmt or "").lower())
    return f"audio.{ext}" if ext else None


def as_dict(resp) -> dict:
    """SDK answer (pydantic object, plain str for response_format=text, or dict) -> dict."""
    if isinstance(resp, str):
        return {"text": resp}
    dump = getattr(resp, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    return dict(resp)


def to_transcript_json(data: dict, language: str = "") -> str:
    """Endpoint answer -> JSON text in the shape of workflows.transcript.TranscriptDoc."""
    segments = []
    for s in data.get("segments") or []:
        text = str(s.get("text") or "").strip()
        if text:
            segments.append({"start": s.get("start"), "end": s.get("end"), "text": text})
    if not segments:  # response_format=json/text: one segment without timing
        text = str(data.get("text") or "").strip()
        if text:
            segments = [{"text": text}]
    lang = language or str(data.get("language") or "fa")
    return json.dumps({"language": lang, "segments": segments}, ensure_ascii=False)


def silent_wav_b64(seconds: int = 1, rate: int = 16000) -> str:
    """A valid silent mono 16-bit WAV, for key tests (no file needed)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * rate * seconds)
    return base64.b64encode(buf.getvalue()).decode()
