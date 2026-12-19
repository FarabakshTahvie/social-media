"""Versions and chats of the company landing page. Reuses resume's shared picture library."""

import hashlib
import shutil

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.landing import kit
from apps.landing.models import LandingSettings, LandingVersion
from apps.resume import service as resume_service
from apps.workflows import runner, skill_runtime
from apps.workflows.models import Run, RunMessage

V = LandingVersion.Status
SRC = LandingVersion.Source
FILE = "landing/landing.md"
GREETING = (
    "صفحه‌ی لندینگ سایت آماده‌ی ویرایش است. بنویس چه تغییری می‌خواهی؛ می‌توانی سند، PDF، صوت یا تصویر پیوست کنی. "
    "هر تغییر یک پیش‌نویس تازه می‌شود و فقط با تایید تو در صفحه‌ی لندینگ منتشر می‌شود."
)


class LandingError(Exception):
    """Persian user-facing error."""


class LintError(LandingError):
    def __init__(self, problems: list[str]):
        super().__init__("؛ ".join(problems[:3]))
        self.problems = problems


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"


def published() -> LandingVersion | None:
    return LandingVersion.objects.filter(status=V.PUBLISHED).first()


def draft() -> LandingVersion | None:
    return LandingVersion.objects.filter(status=V.DRAFT).first()


def latest() -> LandingVersion | None:
    return (
        draft()
        or published()
        or LandingVersion.objects.exclude(status=V.REJECTED).first()
        or LandingVersion.objects.first()
    )


def starter() -> str:
    return """---
title: "فرابخش تهویه | طراحی و اجرای تهویه مطبوع و کانال‌کشی"
description: "طراحی، ساخت و اجرای تخصصی سیستم‌های تهویه مطبوع، کانال‌کشی صنعتی و ساختمانی با کیفیت بالا در فرابخش تهویه."
keywords: ["تهویه مطبوع", "کانال‌کشی", "فرابخش تهویه"]
---

::: hero
# طراحی و اجرای تخصصی تهویه مطبوع
فرابخش تهویه، همراه فنی پروژه‌های ساختمانی و صنعتی در طراحی، ساخت و اجرای کانال و تجهیزات تهویه مطبوع.

[مشاهده رزومه شرکت](cta:resume) [تماس با ما](cta:phone)
:::

::: slot services heading="خدمات ما"
:::

::: features
## چرا فرابخش
- wrench | اندازه‌گیری و طراحی دقیق | بررسی فنی پروژه پیش از ساخت و اجرا.
- building-2 | ساخت با نظارت کارگاهی | تولید استاندارد قطعات و کانال با متریال مناسب.
- truck | ارسال و نصب به‌موقع | هماهنگی کامل با برنامه‌ی زمانی پروژه‌ی شما.
:::

::: slot products heading="محصولات"
:::

::: steps
## مراحل همکاری
- بازدید و نیازسنجی | بررسی وضعیت پروژه و دریافت نقشه‌ها.
- پیش‌فاکتور شفاف | ارائه‌ی مشخصات فنی و زمان‌بندی اجرا.
- ساخت و اجرا | تحویل و راه‌اندازی مطابق استاندارد.
:::

::: slot articles heading="مقاله‌ها"
:::

::: faq
## پرسش‌های متداول
### محدوده‌ی فعالیت فرابخش کجاست؟
اجرای پروژه‌های تهویه مطبوع و کانال‌کشی بر اساس نوع و مقیاس پروژه با هماهنگی تیم فنی انجام می‌شود.
### چطور می‌توانم پیش‌فاکتور بگیرم؟
از طریق شماره‌ی تماس درج‌شده در پایین صفحه یا ارسال مشخصات پروژه با کارشناسان ما در ارتباط باشید.
### آیا رزومه‌ی شرکت قابل مشاهده است؟
بله، از دکمه‌ی مشاهده رزومه شرکت می‌توانید آخرین نسخه‌ی رسمی رزومه را ببینید یا دانلود کنید.
:::

::: cta
## پروژه‌ی خود را با ما در میان بگذارید
[تماس با ما](cta:phone) [مشاهده رزومه](cta:resume)
:::

::: slot contact heading="تماس با ما"
:::
"""


def chat_busy() -> bool:
    return resume_service.chat_busy()


def ensure_idle() -> None:
    if chat_busy():
        raise LandingError("یک گفتگوی رزومه یا لندینگ در حال کار است؛ بعد از پایانش دوباره تلاش کن")


def _next_number() -> int:
    row, _ = LandingSettings.objects.get_or_create(pk=1)
    top = LandingVersion.objects.aggregate(m=Max("number"))["m"] or 0
    n = max(row.last_number, top) + 1
    LandingSettings.objects.filter(pk=1).update(last_number=n)
    return n


@transaction.atomic
def create_draft(
    text: str,
    *,
    source: str,
    note: str = "",
    run_id=None,
    base_number: int | None = None,
    known: set[str] | None = None,
) -> LandingVersion:
    text = normalize(text)
    if problems := kit.lint(text, resume_service.library_ids() if known is None else known):
        raise LintError(problems)
    cur = latest()
    if base_number is not None and (cur.number if cur else None) != base_number:
        raise LandingError("لندینگ در این فاصله عوض شد؛ از نسخه‌ی تازه دوباره شروع کن")
    if cur and cur.sha256 == sha(text):
        raise LandingError("متن با نسخه‌ی فعلی یکی است؛ چیزی تغییر نکرده")
    LandingVersion.objects.filter(status=V.DRAFT).update(
        status=V.SUPERSEDED, decided_at=timezone.now()
    )
    return LandingVersion.objects.create(
        number=_next_number(),
        body=text,
        sha256=sha(text),
        status=V.DRAFT,
        source=source,
        note=note[:300],
        base=cur,
        run_id=run_id,
    )


def save_manual(text: str, base_number: int | None, note: str = "") -> LandingVersion:
    ensure_idle()
    return create_draft(text, source=SRC.USER, note=note or "ویرایش دستی", base_number=base_number)


@transaction.atomic
def publish(number: int) -> LandingVersion:
    ensure_idle()
    v = LandingVersion.objects.filter(number=number, status=V.DRAFT).first()
    if v is None:
        raise LandingError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    now = timezone.now()
    LandingVersion.objects.filter(status=V.PUBLISHED).update(status=V.SUPERSEDED, decided_at=now)
    LandingVersion.objects.filter(pk=v.pk).update(status=V.PUBLISHED, decided_at=now)
    v.refresh_from_db()
    return v


def reject(number: int, feedback: str = "") -> LandingVersion:
    ensure_idle()
    n = LandingVersion.objects.filter(number=number, status=V.DRAFT).update(
        status=V.REJECTED, feedback=feedback.strip()[:500], decided_at=timezone.now()
    )
    if not n:
        raise LandingError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    return LandingVersion.objects.get(number=number)


def restore(number: int) -> LandingVersion:
    ensure_idle()
    old = LandingVersion.objects.filter(number=number).first()
    if old is None:
        raise LandingError("این نسخه وجود ندارد")
    return create_draft(old.body, source=SRC.RESTORE, note=f"بازگردانی نسخه‌ی {old.number}")


def delete_version(number: int) -> None:
    ensure_idle()
    v = LandingVersion.objects.filter(number=number).first()
    if v is None:
        raise LandingError("این نسخه وجود ندارد")
    if v.status == V.PUBLISHED:
        raise LandingError("نسخه‌ی منتشرشده حذف نمی‌شود؛ اول نسخه‌ی دیگری را منتشر کن")
    row, _ = LandingSettings.objects.get_or_create(pk=1)
    if v.number > row.last_number:
        LandingSettings.objects.filter(pk=1).update(last_number=v.number)
    v.delete()


def new_chat() -> Run:
    run = Run.objects.create(
        workflow="landing",
        title=f"لندینگ {timezone.localtime():%m/%d %H:%M}",
        status=Run.Status.DONE,
        skills=skill_runtime.snapshot(),
    )
    RunMessage.objects.create(run=run, role="assistant", content=GREETING)
    return run


def delete_chat(run_id) -> None:
    run = Run.objects.filter(pk=run_id, workflow="landing").first()
    if run is None:
        raise LandingError("این گفتگو وجود ندارد")
    runner.heal_busy(run)
    if run.busy:
        raise LandingError("این گفتگو در حال کار است؛ بعد از پایانش حذفش کن")
    root = runner.workspace_root(run.pk)
    run.delete()
    shutil.rmtree(root, ignore_errors=True)


def prepare(run_id) -> tuple[LandingVersion | None, str]:
    resume_service.sync_run(run_id)
    base = latest()
    written = normalize(base.body if base else starter())
    f = runner.workspace_root(run_id) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(written, encoding="utf-8")
    return base, written


def finish(run_id, base: LandingVersion | None, written: str, summary: str) -> str:
    f = runner.workspace_root(run_id) / FILE
    text = normalize(f.read_text(encoding="utf-8")) if f.is_file() else written
    if text == written:
        return ""
    resume_service.import_used(run_id, text)
    try:
        v = create_draft(
            text,
            source=SRC.AGENT,
            note=" ".join(summary.split())[:300],
            run_id=run_id,
            base_number=base.number if base else None,
        )
    except LintError as exc:
        return "پیش‌نویس لندینگ ساخته نشد؛ هنوز این مشکل‌ها را دارد: " + "؛ ".join(exc.problems[:3])
    except LandingError as exc:
        return f"تغییر ذخیره نشد: {exc}"
    return f"پیش‌نویس نسخه‌ی {v.number} ساخته شد؛ در صفحه‌ی لندینگ پیش‌نمایش در سایت را ببین و تایید یا رد کن."
