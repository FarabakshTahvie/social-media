"""Setup checklist: what is missing before a slide run can work.

One place answers "am I ready?" for the studio page (and, in phase 18, the `doctor` command).
"""

import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from apps.llm import router
from apps.llm.models import Profile, Provider
from apps.services.keys import candidates

# Profiles a slide run needs. Order = the order they are shown in.
REQUIRED = {
    "search_agent": "پژوهش و خلاصه‌ی پژوهش",
    "orchestrator": "سناریو و گفتگوی Orchestrator",
    "writer": "مقاله‌نویس (نوشتن و ویرایش مقاله)",
    "builder": "ساخت و ویرایش اسلاید",
    "image_agent": "ایجنت تصویر (جستجو و توصیف عکس)",
    "web_cleaner": "فیلتر محتوای صفحه‌های وب",
    "image_query": "گسترش جستجوی تصویر",
    "vision": "انتخاب تصویر",
}


@dataclass
class Check:
    key: str
    label: str
    ok: bool
    hint: str = ""
    link: str = ""
    blocks_run: bool = True


@lru_cache(maxsize=4)
def _chromium_ok(_bucket: int) -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:  # noqa: BLE001 - playwright missing/broken is just "not installed"
        return False


def chromium_installed() -> bool:
    """Cached for a minute: launching the Playwright driver costs ~1s."""
    return _chromium_ok(int(time.time() // 60))


def usable_keys(profile) -> dict[str, int]:
    """model slug -> how many keys that step could use right now (active steps only)."""
    out = {}
    for step in profile.steps.select_related("model__provider").filter(model__is_active=True):
        out[step.model.slug] = len(router.usable_keys(step, profile))
    return out


def profile_ready(profile) -> tuple[bool, int, int]:
    """(any step has a usable key, steps with a key, total steps)."""
    counts = usable_keys(profile)
    return any(counts.values()), sum(1 for n in counts.values() if n), len(counts)


def setup_status() -> list[Check]:
    checks: list[Check] = []
    if not Profile.objects.exists():
        return [
            Check(
                "seed",
                "مدل‌ها و پروفایل‌ها ساخته نشده‌اند",
                False,
                "در ترمینال: uv run python manage.py seed_models",
            )
        ]
    for slug, label in REQUIRED.items():
        p = Profile.objects.filter(slug=slug, is_active=True).first()
        ok = bool(p) and any(usable_keys(p).values())
        checks.append(
            Check(
                f"profile-{slug}",
                f"{label}: دست‌کم یک مدل با کلید فعال",
                ok,
                "کلید مدل‌های این پروفایل را اضافه کن یا گام دیگری به آن بده",
                "/panel/keys/" if p else "/panel/models/",
            )
        )
    for svc, label, hint in [
        (
            "tavily",
            "جستجوی وب (Tavily)",
            "بدون آن پژوهش وب و یافتن تصویر کار نمی‌کند؛ ورودی «متن یا صوت» بدون پژوهش وب می‌شود",
        ),
        (
            "firecrawl",
            "تصویر و خواندن صفحه (Firecrawl)",
            "بدون آن تصویری پیدا نمی‌شود و اسلایدها بی‌عکس می‌مانند",
        ),
    ]:
        checks.append(
            Check(f"svc-{svc}", f"کلید {label}", bool(candidates(svc)), hint, "/panel/keys/", False)
        )
    checks.append(
        Check(
            "chromium",
            "Chromium برای رندر اسلاید",
            chromium_installed(),
            "در ترمینال: uv run playwright install chromium",
        )
    )
    for pr in Provider.objects.filter(
        kind=Provider.Kind.OPENAI_COMPAT, is_active=True, keys__isnull=False
    ).distinct():
        if not pr.base_url:
            checks.append(
                Check(
                    f"base-{pr.slug}",
                    f"آدرس API برای {pr.name} خالی است",
                    False,
                    "در کارت همین ارائه‌دهنده در صفحه‌ی کلیدها آدرس را بگذار",
                    "/panel/keys/",
                )
            )
    tp = Profile.objects.filter(slug="transcript", is_active=True).first()
    if tp is not None:
        has_whisper = any(
            len(router.usable_keys(step, tp)) > 0
            for step in tp.steps.select_related("model__provider").filter(
                model__is_active=True, model__api="transcriptions"
            )
        )
        if not has_whisper:
            checks.append(
                Check(
                    "transcript-whisper",
                    "پروفایل رونویسی (Whisper برای webm)",
                    False,
                    "Gemini رسمی webm را پشتیبانی نمی‌کند؛ برای رونویسی صدای مرورگر Chrome یک کلید Whisper فعال لازم است",
                    "/panel/keys/",
                    False,
                )
            )
    if not (settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN):
        checks.append(
            Check(
                "farabakhsh-sync",
                "اتصال همگام‌سازی به سایت فرابخش",
                False,
                "FARABAKHSH_BASE_URL یا FARABAKHSH_SYNC_TOKEN تنظیم نشده است",
                "/panel/site/",
                False,
            )
        )
    if not settings.PUBLIC_BASE_URL:
        checks.append(
            Check(
                "public-base-url",
                "آدرس عمومی سرور (PUBLIC_BASE_URL)",
                False,
                "برای انتشار اینستاگرام و لینک‌های عمومی لازم است",
                "/panel/social/",
                False,
            )
        )
    return checks


def blocking(checks: list[Check] | None = None) -> list[Check]:
    return [
        c for c in (checks if checks is not None else setup_status()) if not c.ok and c.blocks_run
    ]


def warnings(checks: list[Check] | None = None) -> list[Check]:
    return [
        c
        for c in (checks if checks is not None else setup_status())
        if not c.ok and not c.blocks_run
    ]
