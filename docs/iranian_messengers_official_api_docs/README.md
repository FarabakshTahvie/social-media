# پکیج کامل مستندات رسمی API پیام‌رسان‌های ایرانی (بله، روبیکا و ایتا)

این بسته شامل متن کامل و دست‌نخورده‌ی مستندات رسمی استخراج‌شده از مراجع رسمی هر سه پیام‌رسان است:

## ۱. بله (`bale/`)
منبع رسمی: `https://docs.bale.ai`
- `01_bale_bot_api.md`: مستندات کامل Bot API بله (`https://tapi.bale.ai/bot<token>/<METHOD>`)، API کسب‌وکاری (`https://tapi.bale.ai/business/bot/`)، تمام مدل‌ها، متدهای ارسال پیام و مدیا، کانال/گروه، استیکر و پرداخت
- `02_bale_links.md`: ساختار پیوندهای عمیق (شروع بازو و مینی‌اپ)
- `03_bale_miniapp.md`: مستندات کامل مینی‌اپ بله
- `04_bale_safir_api.md`: مستندات سرویس سفیر (`https://safir.bale.ai/api/v3/send_message`)

## ۲. روبیکا (`rubika/`)
منبع رسمی: `https://rubika.ir/botapi` (نسخه Bot API v3)
- `01_intro.md`: معرفی، ساخت بات با `@BotFather`، الگوی آدرس `POST https://botapi.rubika.ir/v3/{token}/{method}` و Webhook / Long Polling
- `02_methods.md`: مستندات کامل ۲۳ متد رسمی با پارامترها و مثال‌های cURL / Python / Node.js
- `03_models.md`: تمام مدل‌ها (Models) و مقادیر Enum
- `04_group_channel.md`: مدیریت بات در گروه‌ها و کانال‌ها، دسترسی‌ها و محدودیت‌ها

## ۳. ایتا (`eitaa/`)
منابع رسمی: `https://eitaayar.ir/assets/download/API_eitaayar.ir.pdf` و `https://github.com/eitaa/Documentation`
- `API_eitaayar.ir.pdf`: فایل PDF اصلی مستندات رسمی API ایتایار (ارسال پیام و فایل به کانال و گروه با `@sender`)
- `API_eitaayar.ir.md`: متن کامل استخراج‌شده از PDF ایتایار (`getMe`، `sendMessage`، `sendFile`)
- `eitaa_miniapp_sendmessage.md`: مستندات رسمی ارسال پیام خصوصی به کاربر در برنامک (Mini App)
- `miniapp_JsSDK.md`, `miniapp_AuthorizationViaHash.md`, `miniapp_ValidateHash.md`: مستندات تکمیلی برنامک‌های ایتا

---

## وضعیت پیاده‌سازی زیرساخت ارسال یک‌طرفه (Social Publishing Infrastructure)

### کارهای انجام‌شده:
- **گسترش مدل‌ها (`apps/social/models.py` و Migration `0002`)**: افزودن پلتفرم‌های `bale` (بله)، `rubika` (روبیکا) و `eitaa` (ایتا) در `SocialAccount` و `SocialPost`.
- **کلاینت‌های REST پیام‌رسان‌ها**:
  - `apps/social/bale.py`: ارسال گروهی اسلایدها با متد نیتیو `sendMediaGroup` + پشتیبانی از تست اتصال (`getMe`, `getChat`, `getChatMember`).
  - `apps/social/rubika.py`: پیاده‌سازی جریان آپلود دو مرحله‌ای (`requestSendFile` -> آپلود فایل -> `sendFile`) و ارسال متوالی اسلایدها به کانال + تست اتصال (`getMe`, `getChat`).
  - `apps/social/eitaa.py`: پیاده‌سازی ارسال فایل و کپشن به کانال با وب‌سرویس ایتایار (`sendFile`) + تست اتصال (`getMe`).
- **لایه انتشار (`apps/social/publish.py`)**: گسترش `propose`، `send` و پیام‌های بازخورد تایید/رد برای پشتیبانی از تمام پلتفرم‌های جدید.
- **پنل مدیریت شبکه اجتماعی (`/panel/social/`)**:
  - افزودن فرم‌ها (`apps/panel/forms_social.py`)، اکشن‌های ذخیره/تست اتصال (`apps/panel/views_social.py`, `urls.py`) و کارت‌های رابط کاربری مجزا (`_social_bale.html`, `_social_rubika.html`, `_social_eitaa.html`) برای ثبت رمزنگاری‌شده توکن‌ها، شناسه کانال و آدرس پایه.

### بخش‌های باقی‌مانده از زیرساخت:
1. **اتصال به ورکفلوی ایجنت‌ها (Orchestrator)**:
   - افزودن ابزارهای `publish_bale`، `publish_rubika`، `publish_eitaa` (یا ابزار یکپارچه `publish_social`) در `apps/workflows/orchestrate.py`.
   - به‌روزرسانی `PUBLISH_RULES` در `apps/workflows/prompts.py` و دیکشنری `TOOL_FA` در `apps/panel/labels.py`.
2. **ویژگی‌های اختیاری و تکمیلی (در صورت نیاز)**:
   - پشتیبانی از پارامترهای زمان‌بندی و حذف خودکار در ایتایار (`date` و `viewCountForDelete`) در فرم پیش‌نمایش یا تنظیمات ارسال.
   - پشتیبانی از ارسال فایل‌های غیرتصویری (سند/PDF/ویدیو) در `publish.py` علاوه بر اسلایدهای رندرشده (`renders/main/*.png`).
   - نوشتن تست‌های واحد و یکپارچه برای کلاینت‌ها و پنل بله، روبیکا و ایتا در `tests/test_social.py` و اجرای تست با توکن‌های واقعی.
