# فاز ۶ — ماژول ترنسکریپت (مستقل و قابل استفاده‌ی مجدد)

**هدف:** یک زیرگراف مستقل که ورودی را به `TranscriptDoc` تبدیل می‌کند: **صوت** (با Gemini و پروفایل `transcript`) یا **متن خام**. هم به‌تنهایی از پنل اجرا شود (`workflow=transcript`) و هم بعداً به‌عنوان یک نود داخل هر گراف بزرگ‌تر (مثلاً ساخت اسلاید از پادکست).
**پیش‌نیاز:** فازهای ۲ و ۴ و ۵ (`generate_model`).

## طراحی
- **قرارداد خروجی:** `TranscriptDoc{language, segments[{start, end, speaker, text}]}`؛ بقیه‌ی سیستم فقط همین را می‌شناسد، نه جزئیات مدل.
- **ورودی `source`:** `{"kind":"audio","path":"…","language":"fa"}` یا `{"kind":"text","text":"…"}`.
- **صوت:** فایل به‌صورت base64 در یک part از نوع `input_audio` به Gemini می‌رود (سقف inline حدود ۱۸MB؛ بالاتر از آن باید تکه‌تکه یا با Files API شود، که عمداً پیاده نشده). فرمت‌ها: mp3, wav, m4a (به‌صورت `audio/mp4`), aac, ogg, flac.
- **پیام سیستم** مدل را مقید می‌کند: خلاصه نکن، ترجمه نکن، چیزی نساز، بخش نامفهوم را `[نامفهوم]` بگذار.
- **اتصال به مدل‌ها:** پروفایل `transcript` فقط یک گام Gemini دارد؛ می‌توانی از پنل گام دوم اضافه کنی (مدل دیگر با پشتیبانی صوت).
- **لاگ:** `redact` بایت صوت را از `LLMCall.request` حذف می‌کند (فقط `[audio N chars]`).
- **استفاده در گراف دیگر:** `parent.add_node("transcript", transcript.build_graph())` و state مشترک با کلیدهای `source` و `transcript`.

## وظایف
1. `apps/workflows/transcript.py`.
2. پشتیبانی `input_audio` در آداپتر Gemini و `redact` (کد در فاز ۲ هست؛ تستش را اینجا بزن).
3. ثبت گراف با `register("transcript")` و import در `graphs/__init__.py`.
4. تست.

## کد مرجع
**`apps/workflows/transcript.py`**

```python
"""Transcript module: standalone, reusable. Input: audio file OR plain text. Output: TranscriptDoc."""

import base64
from pathlib import Path
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from apps.llm.structured import generate_model
from apps.workflows.registry import register

MAX_INLINE_BYTES = 18 * 1024 * 1024  # Gemini inline limit is ~20MB; above this use the Files API
FORMATS = {
    ".mp3": "mp3",
    ".wav": "wav",
    ".m4a": "mp4",
    ".aac": "aac",
    ".ogg": "ogg",
    ".flac": "flac",
}


class Segment(BaseModel):
    start: float | None = None  # seconds
    end: float | None = None
    speaker: str | None = None
    text: str


class TranscriptDoc(BaseModel):
    language: str = "fa"
    segments: list[Segment]

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.segments)


def transcribe_audio(path: Path, *, run_id=None, language_hint: str = "fa") -> TranscriptDoc:
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        raise ValueError(f"unsupported audio type {path.suffix}; supported: {sorted(FORMATS)}")
    data = path.read_bytes()
    if len(data) > MAX_INLINE_BYTES:
        raise ValueError("audio too large for inline upload: split it or add Files API support")
    msgs = [
        {
            "role": "system",
            "content": "You are a precise transcription engine. Never summarize, "
            "never translate, never invent words. Mark unclear audio as [نامفهوم].",
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"Transcribe this audio (expected language: {language_hint}). "
                    "Split into segments with start/end seconds and speaker labels when you can tell.",
                },
                {
                    "type": "input_audio",
                    "input_audio": {"data": base64.b64encode(data).decode(), "format": fmt},
                },
            ],
        },
    ]
    return generate_model("transcript", msgs, TranscriptDoc, run_id=run_id, agent="transcript")


def normalize_text(text: str, language: str = "fa") -> TranscriptDoc:
    paras = [p.strip() for p in text.replace("\r", "").split("\n\n") if p.strip()]
    return TranscriptDoc(language=language, segments=[Segment(text=p) for p in paras])


class TState(TypedDict, total=False):
    source: dict  # {"kind": "audio", "path": "..."} or {"kind": "text", "text": "..."}
    transcript: dict
    result: dict


def _transcribe(state, config):
    run_id = config["configurable"].get("run_id")
    doc = transcribe_audio(
        Path(state["source"]["path"]),
        run_id=run_id,
        language_hint=state["source"].get("language", "fa"),
    )
    return {"transcript": doc.model_dump()}


def _normalize(state):
    return {"transcript": normalize_text(state["source"]["text"]).model_dump()}


def _finish(state):
    return {"result": {"transcript": state["transcript"]}}


def build_graph(checkpointer=None):
    g = StateGraph(TState)
    g.add_node("transcribe", _transcribe)
    g.add_node("normalize", _normalize)
    g.add_node("finish", _finish)
    g.add_conditional_edges(
        START,
        lambda s: "transcribe" if s["source"]["kind"] == "audio" else "normalize",
        ["transcribe", "normalize"],
    )
    g.add_edge("transcribe", "finish")
    g.add_edge("normalize", "finish")
    g.add_edge("finish", END)
    return g.compile(checkpointer=checkpointer)


# Usable alone from the panel (workflow='transcript') ...
register("transcript")(build_graph)
# ... and later as a node of any bigger graph:  parent.add_node("transcript", build_graph())
```

### تست
**`tests/test_transcript.py`**

```python
import base64
import json

import pytest

from apps.llm.types import ChatResult
from apps.workflows import transcript


def test_transcript_audio_and_text_paths(monkeypatch, tmp_path):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"ID3fake")
    seen = {}

    def fake_generate(profile, messages, **kw):
        seen["profile"], seen["messages"] = profile, messages
        return ChatResult(
            text=json.dumps(
                {"language": "fa", "segments": [{"start": 0, "end": 2.5, "text": "سلام"}]}
            )
        )

    monkeypatch.setattr("apps.llm.router.generate", fake_generate)
    g = transcript.build_graph()
    out = g.invoke(
        {"source": {"kind": "audio", "path": str(audio)}}, {"configurable": {"run_id": "r1"}}
    )
    assert out["result"]["transcript"]["segments"][0]["text"] == "سلام"
    part = seen["messages"][1]["content"][1]["input_audio"]
    assert seen["profile"] == "transcript" and part["format"] == "mp3"
    assert base64.b64decode(part["data"]) == b"ID3fake"
    out = g.invoke({"source": {"kind": "text", "text": "پاراگراف یک\n\nپاراگراف دو"}})
    assert [s["text"] for s in out["result"]["transcript"]["segments"]] == [
        "پاراگراف یک",
        "پاراگراف دو",
    ]
    with pytest.raises(ValueError):
        transcript.transcribe_audio(tmp_path / "x.txt")
```

(تست `test_audio_part_and_redaction` در `tests/test_llm_adapters.py` هم این فاز را پوشش می‌دهد.)

## معیار پذیرش
- [ ] هر دو تست سبز.
- [ ] **روی ماشین خودت:** یک فایل mp3 کوتاه فارسی را از پنل (`workflow=transcript`, input `{"source": {"kind": "audio", "path": "/abs/a.mp3"}}`) اجرا کن؛ `output.transcript.segments` پر شود و در تایم‌لاین مصرف توکن Gemini دیده شود.
- [ ] ورودی متنی بدون هیچ تماس مدل به سگمنت‌های پاراگرافی تبدیل می‌شود.

## دام‌ها
- Gemini خروجی JSON را گاهی با fence یا متن اطراف می‌دهد؛ `generate_model` هر دو را تحمل می‌کند و در شکست یک بار برای ترمیم برمی‌گردد.
- زمان‌بندی (start/end) را مدل تخمین می‌زند و دقیق نیست؛ اگر برای زیرنویس لازم شد، فاز جدا با ابزار تشخیص گفتار لازم است.
