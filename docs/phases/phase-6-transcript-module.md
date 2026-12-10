# فاز ۶ — ماژول ترنسکریپت (مستقل و قابل استفاده‌ی مجدد)

**هدف:** یک زیرگراف مستقل که ورودی را به `TranscriptDoc` تبدیل می‌کند: **صوت** (با Gemini و پروفایل `transcript`) یا **متن خام**. هم به‌تنهایی از پنل اجرا شود (`workflow=transcript`) و هم بعداً به‌عنوان یک نود داخل هر گراف بزرگ‌تر (مثلاً ساخت اسلاید از پادکست).
**پیش‌نیاز:** فازهای ۲ و ۴ و ۵ (`generate_model`).

## طراحی
- **قرارداد خروجی:** `TranscriptDoc{language, segments[{start, end, speaker, text}]}`؛ بقیه‌ی سیستم فقط همین را می‌شناسد، نه جزئیات مدل.
- **ورودی `source`:** `{"kind":"audio","path":"…","language":"fa"}` یا `{"kind":"text","text":"…"}`.
- **اتصال به مدل‌ها:** پروفایل `transcript` فقط یک گام Gemini دارد؛ می‌توانی از پنل گام دوم اضافه کنی (مدل دیگر با پشتیبانی صوت).
- **لاگ:** `redact` بایت صوت را از `LLMCall.request` حذف می‌کند (فقط `[audio N chars]`).
- **استفاده در گراف دیگر:** `parent.add_node("transcript", transcript.build_graph())` و state مشترک با کلیدهای `source` و `transcript`.

## وظایف
1. `apps/workflows/transcript.py`.
2. پشتیبانی `input_audio` در آداپتر Gemini و `redact` (کد در فاز ۲ هست؛ تستش را اینجا بزن).
3. ثبت گراف با `register("transcript")` و import در `graphs/__init__.py`.
4. تست.

## فایل‌های پیاده‌سازی
**`apps/workflows/transcript.py`** — مدل‌ها، دو مسیر ورودی و گراف:
- `Segment` با `start`/`end` (ثانیه، `float | None`)، `speaker` (`str | None`) و `text` (اجباری)؛ `TranscriptDoc` با `language` (پیش‌فرض `"fa"`) و `segments`، و پراپرتی `text` که متن سگمنت‌ها را با `\n` می‌چسباند.
- `transcribe_audio(path, *, run_id=None, language_hint="fa")`: پسوند از `FORMATS` خوانده می‌شود (`.mp3`→mp3، `.wav`→wav، `.m4a`→mp4، `.aac`، `.ogg`، `.flac`)؛ پسوند ناشناخته یا حجم بیش از `MAX_INLINE_BYTES` (۱۸MB، سقف inline Gemini) → `ValueError` (بالاتر از آن باید تکه‌تکه یا Files API شود، که عمداً پیاده نشده). پیام‌ها: system با قید «خلاصه/ترجمه/ساختن نکن، نامفهوم = `[نامفهوم]`» و user با دو part — متن راهنما (زبان مورد انتظار + درخواست start/end و speaker) و `input_audio` با `data`ی base64 و `format`. خروجی از `generate_model("transcript", msgs, TranscriptDoc, run_id=run_id, agent="transcript")`.
- `normalize_text(text, language="fa")`: حذف `\r`، تقسیم روی `\n\n`، انداختن پاراگراف‌های خالی و ساخت یک `Segment` بی‌زمان برای هر پاراگراف — بدون هیچ تماس مدل.
- گراف: `TState` با کلیدهای `source`، `transcript`، `result`؛ `_transcribe` مسیر را از `state["source"]["path"]` و `run_id` را از `config["configurable"].get("run_id")` می‌گیرد و `model_dump()` را در `transcript` می‌نشاند؛ `_normalize` همین کار را برای متن می‌کند؛ `_finish` خروجی را در `result` به شکل `{"transcript": …}` می‌بندد. `build_graph(checkpointer=None)` با یک edge شرطی از `START` بر اساس `source["kind"] == "audio"` به `transcribe` یا `normalize` می‌رود، هر دو به `finish` و `finish` به `END`؛ در پایان `compile(checkpointer=checkpointer)`.
- `register("transcript")(build_graph)` اجرا از پنل را ممکن می‌کند؛ همان `build_graph()` بدون آرگومان به‌عنوان نود گراف بزرگ‌تر هم کار می‌کند.

## تست‌ها
**`tests/test_transcript.py`** — `test_transcript_audio_and_text_paths` با `monkeypatch` روی `apps.llm.router.generate` (تابعی که `ChatResult` با JSON ثابت `{"language":"fa","segments":[{"start":0,"end":2.5,"text":"سلام"}]}` برمی‌گرداند) ثابت می‌کند:
- مسیر صوت: `segments[0]["text"]` می‌شود «سلام»؛ پروفایل ارسالی `transcript` است؛ part دوم پیام user از نوع `input_audio` با `format == "mp3"` است و base64 آن دقیقاً بایت‌های فایل (`b"ID3fake"`) را برمی‌گرداند.
- مسیر متن: ورودی `"پاراگراف یک\n\nپاراگراف دو"` دو سگمنت پاراگرافی می‌دهد.
- پسوند پشتیبانی‌نشده (`x.txt`) در `transcribe_audio` به `ValueError` می‌خورد.

(تست `test_audio_part_and_redaction` در `tests/test_llm_adapters.py` هم این فاز را پوشش می‌دهد.)

## معیار پذیرش
- [ ] هر دو تست سبز.
- [ ] **روی ماشین خودت:** یک فایل mp3 کوتاه فارسی را از پنل (`workflow=transcript`, input `{"source": {"kind": "audio", "path": "/abs/a.mp3"}}`) اجرا کن؛ `output.transcript.segments` پر شود و در تایم‌لاین مصرف توکن Gemini دیده شود.
- [ ] ورودی متنی بدون هیچ تماس مدل به سگمنت‌های پاراگرافی تبدیل می‌شود.

## دام‌ها
- Gemini خروجی JSON را گاهی با fence یا متن اطراف می‌دهد؛ `generate_model` هر دو را تحمل می‌کند و در شکست یک بار برای ترمیم برمی‌گردد.
- زمان‌بندی (start/end) را مدل تخمین می‌زند و دقیق نیست؛ اگر برای زیرنویس لازم شد، فاز جدا با ابزار تشخیص گفتار لازم است.
