# مستند اندپوینت رونویسی صوت (`POST /api/transcribe/`)

این اندپوینت برای ارسال فایل صوتی از پروژه‌های دیگر (یا اسکریپت‌ها) روی سرور و دریافت متن رونویسی‌شده به همراه سگمنت‌هاست.
درخواست به‌صورت **هم‌زمان (synchronous)** از همان موتور رونویسی پنل (`transcribe_audio` با پروفایل `transcript`: Gemini و/یا Whisper) عبور می‌کند و بدون ساخت `Run` یا اجرای گراف LangGraph اجرا می‌شود.

---

## ۱. فعال‌سازی و تنظیم توکن

اندپوینت فقط زمانی فعال است که متغیر `TRANSCRIBE_API_TOKEN` در فایل `.env` مقدار داشته باشد. اگر این متغیر خالی باشد، اندپوینت به‌طور کامل غیرفعال است و `404` برمی‌گرداند.

ساخت توکن امن:

```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```

سپس مقدار آن را در `.env` بگذارید و سرور را ری‌استارت کنید:

```env
TRANSCRIBE_API_TOKEN=your-generated-token
```

> **نکته‌ی امنیتی:** این مسیر `csrf_exempt` است و تنها لایه‌ی محافظتی آن همین توکن Bearer (مقایسه‌شده با `hmac.compare_digest`) است. توکن را فقط در `.env` نگه دارید و سرور را بدون پروکسی امن روی شبکه‌ی عمومی باز نگذارید.

---

## ۲. مشخصات درخواست

- **مسیر:** `POST /api/transcribe/`
- **هدر احراز هویت:** `Authorization: Bearer <TRANSCRIBE_API_TOKEN>`
- **نوع بدنه:** `multipart/form-data`

### فیلدهای ورودی

| فیلد | اجباری؟ | مقدار / محدودیت | پیش‌فرض |
| --- | --- | --- | --- |
| `file` | بله | فایل صوتی با یکی از پسوندهای `.mp3`, `.wav`, `.m4a`, `.aac`, `.ogg`, `.flac`؛ حداکثر حجم **۱۸ مگابایت** (`18 * 1024 * 1024` بایت) | — |
| `language` | خیر | کد زبان ۲ تا ۳ حرفی انگلیسی (`^[a-z]{2,3}$`، مثلاً `fa` یا `en`) به‌عنوان راهنمای مدل | `fa` |

> **نکته درباره‌ی `.aac` و Whisper:** در صورت استفاده از مدل Whisper در گام اول پروفایل `transcript`، فرمت `.aac` در گام Whisper رد (skip) می‌شود و به گام بعدی (مثلاً Gemini) می‌افتد. فرمت‌های `.mp3`، `.wav`، `.m4a`، `.ogg` و `.flac` مستقیماً پشتیبانی می‌شوند.

---

## ۳. پاسخ موفق (`200 OK`)

خروجی با `Content-Type: application/json` و کاراکترهای UTF-8 (`ensure_ascii=False`) برمی‌گردد:

```json
{
  "language": "fa",
  "text": "متن کامل خط به خط...",
  "segments": [
    {
      "start": 0.0,
      "end": 4.2,
      "speaker": "گوینده ۱",
      "text": "جمله‌ی اول..."
    },
    {
      "start": 4.2,
      "end": 9.8,
      "speaker": null,
      "text": "جمله‌ی دوم..."
    }
  ]
}
```

### فیلدهای پاسخ

| فیلد | نوع | توضیح |
| --- | --- | --- |
| `language` | `string` | کد زبان تشخیص‌داده‌شده یا راهنمای ارسالی |
| `text` | `string` | متن کامل رونویسی (اتصال `text` سگمنت‌ها با `\n`) |
| `segments` | `array<object>` | فهرست بخش‌های زمانی: `start` (`float \| null` بر حسب ثانیه)، `end` (`float \| null`)، `speaker` (`string \| null`) و `text` (`string`) |

---

## ۴. کدهای خطا

| کد وضعیت | نمونه بدنه (`JSON` یا وضعیت) | دلیل |
| --- | --- | --- |
| `400` | `{"error": "multipart field 'file' is required"}` | فیلد `file` ارسال نشده است |
| `400` | `{"error": "unsupported audio type; use one of ['.aac', '.flac', '.m4a', '.mp3', '.ogg', '.wav']"}` | پسوند فایل مجاز نیست |
| `400` | `{"error": "language must be a 2-3 letter code like fa or en"}` | فرمت `language` نامعتبر است |
| `401` | `{"error": "unauthorized"}` | هدر `Authorization: Bearer ...` وجود ندارد یا توکن نادرست است |
| `404` | — (بدنه‌ی استاندارد 404 جنگو) | `TRANSCRIBE_API_TOKEN` در `.env` خالی است |
| `405` | — | متد HTTP چیزی جز `POST` است |
| `413` | `{"error": "audio is larger than 18 MB"}` | حجم فایل از ۱۸ مگابایت بیشتر است |
| `502` | `{"error": "transcription failed", "detail": "..."}` | خطای provider/مدل یا ساختار خروجی (`detail` با `safe_error` پاک‌سازی شده است و کلید API هرگز در آن نمی‌آید) |

---

## ۵. نمونه‌های استفاده

> **مهم:** چون درخواست هم‌زمان است و ممکن است بسته به طول صوت چند دقیقه طول بکشد، مقدار `timeout` کلاینت را بلند بگذارید و سرور را با `make run-stable` (بدون `--reload`) اجرا کنید.

### `curl`

```bash
curl -X POST http://127.0.0.1:8000/api/transcribe/ \
  -H "Authorization: Bearer $TRANSCRIBE_API_TOKEN" \
  -F file=@a.mp3 \
  -F language=fa \
  --max-time 600
```

### Python (`httpx`)

```python
import httpx

token = "..."  # مقدار TRANSCRIBE_API_TOKEN

with open("a.mp3", "rb") as f:
    r = httpx.post(
        "http://127.0.0.1:8000/api/transcribe/",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("a.mp3", f, "audio/mpeg")},
        data={"language": "fa"},
        timeout=600,
    )

r.raise_for_status()
data = r.json()
print(data["text"])
for seg in data["segments"]:
    print(seg["start"], seg["end"], seg["speaker"], seg["text"])
```

### JavaScript / Node (`fetch`)

```js
import fs from "node:fs";

const form = new FormData();
form.append("file", new Blob([fs.readFileSync("a.mp3")]), "a.mp3");
form.append("language", "fa");

const res = await fetch("http://127.0.0.1:8000/api/transcribe/", {
  method: "POST",
  headers: { Authorization: `Bearer ${process.env.TRANSCRIBE_API_TOKEN}` },
  body: form,
  signal: AbortSignal.timeout(600_000),
});

if (!res.ok) {
  throw new Error(`HTTP ${res.status}: ${await res.text()}`);
}
const data = await res.json();
console.log(data.text);
```

---

## ۶. نکات عملیاتی

- فایل ارسالی موقتاً در `media/transcribe-tmp/` ذخیره و در بلوک `finally` بلافاصله پس از پایان یا خطا پاک می‌شود.
- کلیدها، fallback بین مدل‌ها و ثبت مصرف در `LLMCall` (با `agent="transcript"`, `run_id=None`) دقیقاً مطابق تنظیمات پروفایل `transcript` در پنل انجام می‌شود.
- برای اطمینان از آماده‌بودن سرویس، لااقل یک کلید فعال روی یکی از مدل‌های پروفایل `transcript` در `/panel/models/` و `/panel/keys/` داشته باشید.
