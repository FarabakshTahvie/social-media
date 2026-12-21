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


def test_transcribe_audio_normalizes_webm_to_wav_when_ffmpeg_exists(monkeypatch, tmp_path):
    webm = tmp_path / "voice.webm"
    webm.write_bytes(b"\x1a\x45\xdf\xa3fakewebm")
    wav_payload = b"RIFF" + (b"\x00" * 100)
    seen = {}

    def fake_which(name):
        return "/usr/bin/ffmpeg" if name == "ffmpeg" else None

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        out_path = cmd[-1]
        from pathlib import Path

        Path(out_path).write_bytes(wav_payload)

        class P:
            returncode = 0

        return P()

    def fake_generate(profile, messages, **kw):
        seen["part"] = messages[1]["content"][1]["input_audio"]
        return ChatResult(text=json.dumps({"language": "fa", "segments": [{"text": "تست"}]}))

    monkeypatch.setattr(transcript.shutil, "which", fake_which)
    monkeypatch.setattr(transcript.subprocess, "run", fake_run)
    monkeypatch.setattr("apps.llm.router.generate", fake_generate)

    doc = transcript.transcribe_audio(webm, language_hint="fa")
    assert doc.text == "تست"
    assert seen["part"]["format"] == "wav"
    assert base64.b64decode(seen["part"]["data"]) == wav_payload
    assert seen["cmd"][0] == "/usr/bin/ffmpeg"
