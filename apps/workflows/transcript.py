"""Transcript module: standalone, reusable. Input: audio file OR plain text. Output: TranscriptDoc."""

import base64
import shutil
import subprocess
import tempfile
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
    ".webm": "webm",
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


def _normalize_webm_for_whisper(path: Path) -> tuple[bytes, str]:
    """Transcode .webm to 16kHz mono WAV when ffmpeg is installed.

    Some Whisper gateways reject browser-recorded WebM files with:
    "webm duration parsing requires full EBML parser".
    """
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return path.read_bytes(), "webm"
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        out_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [ffmpeg, "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(out_path)],
            capture_output=True,
            timeout=60,
            check=False,
        )
        if proc.returncode == 0 and out_path.exists() and out_path.stat().st_size > 44:
            return out_path.read_bytes(), "wav"
        return path.read_bytes(), "webm"
    except (OSError, subprocess.TimeoutExpired):
        return path.read_bytes(), "webm"
    finally:
        out_path.unlink(missing_ok=True)


def transcribe_audio(path: Path, *, run_id=None, language_hint: str = "fa") -> TranscriptDoc:
    path = Path(path)
    fmt = FORMATS.get(path.suffix.lower())
    if not fmt:
        raise ValueError(f"unsupported audio type {path.suffix}; supported: {sorted(FORMATS)}")
    raw_size = path.stat().st_size
    if raw_size > MAX_INLINE_BYTES:
        raise ValueError("audio too large for inline upload: split it or add Files API support")
    if fmt == "webm":
        data, fmt = _normalize_webm_for_whisper(path)
        if len(data) > MAX_INLINE_BYTES:
            data, fmt = path.read_bytes(), "webm"
    else:
        data = path.read_bytes()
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
                    "input_audio": {
                        "data": base64.b64encode(data).decode(),
                        "format": fmt,
                        "language": language_hint,  # hint for transcription endpoints (Whisper)
                    },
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
