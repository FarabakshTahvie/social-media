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
