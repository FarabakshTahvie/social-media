"""Persian labels for profiles, agents and key-test errors.

The database keeps slugs/kind strings (data); this module is only the UI's dictionary.
"""

PROFILE_LABELS = {
    "chat": ("گفتگوی آزمایشگاه", "برای آزمودن مدل و کلید"),
    "transcript": ("تبدیل صوت به متن", "فقط مدل‌هایی که صوت را می‌فهمند (Gemini)"),
    "web_cleaner": ("فیلتر صفحه‌های وب", "ارزان و سریع؛ خلاصه‌ی مرتبط از صفحه"),
    "search_agent": ("پژوهشگر", "جستجو، خواندن صفحه‌ها و ساخت خلاصه‌ی پژوهش"),
    "orchestrator": ("Orchestrator", "نوشتن سناریو و گفتگوی پس از ساخت؛ مدل قوی‌تر"),
    "builder": ("سازنده و ویرایشگر اسلاید", "کد HTML و رفع خطای رندر؛ بیشترین مصرف توکن"),
    "skill_author": ("سازنده‌ی اسکیل", "تبدیل اسلاید خوب به قالب"),
    "image_query": ("گسترش جستجوی تصویر", "یک تماس کوچک برای هر تصویر"),
    "vision": ("انتخاب و بررسی تصویر", "انتخاب تصویر و بازبینی یکدستی اسلایدها"),
}
PROFILE_ORDER = [
    "orchestrator",
    "builder",
    "search_agent",
    "vision",
    "image_query",
    "web_cleaner",
    "transcript",
    "skill_author",
    "chat",
]

AGENT_LABELS = {
    "orchestrator": "ارکستراتور",
    "builder": "سازنده",
    "editor": "ویرایشگر",
    "research": "پژوهشگر",
    "source": "منبع",
    "image_finder": "یابنده‌ی تصویر",
    "skill_author": "سازنده‌ی اسکیل",
    "web_cleaner": "فیلتر وب",
    "transcript": "ترنسکریپت",
    "qa": "بازبین بصری",
    "lab": "آزمایشگاه",
    "playground": "آزمایشگاه",
}

KEY_ERRORS = {
    "auth": "کلید نامعتبر یا بدون دسترسی",
    "rate_limit": "محدودیت سرعت؛ چند ثانیه بعد دوباره تلاش کن",
    "quota": "سهمیه یا اعتبار تمام شده",
    "network": "اتصال به سرویس برقرار نشد (شبکه یا آدرس را بررسی کن)",
    "timeout": "پاسخ نیامد (timeout)",
    "bad_request": "درخواست رد شد؛ model_id یا base_url را بررسی کن",
    "content_filter": "فیلتر محتوا پاسخ را مسدود کرد",
    "overloaded": "سرویس شلوغ است؛ بعداً دوباره",
    "server": "خطای سمت سرویس؛ بعداً دوباره",
    "unknown": "خطای ناشناخته؛ پیام خام را ببین",
}


def profile_label(slug: str) -> tuple[str, str]:
    """(Persian name, one-line description); unknown slugs fall back to the slug itself."""
    return PROFILE_LABELS.get(slug, (slug, ""))


def profile_order(slug: str) -> int:
    return PROFILE_ORDER.index(slug) if slug in PROFILE_ORDER else len(PROFILE_ORDER)


SUFFIX_FA = {"plan": "برنامه‌ریزی", "review": "بازبینی"}


def agent_label(agent: str) -> str:
    """'builder:s2' -> 'سازنده · s2'. Unknown agents keep their raw name."""
    base, _, suffix = (agent or "").partition(":")
    name = AGENT_LABELS.get(base, base or "—")
    return f"{name} · {SUFFIX_FA.get(suffix, suffix)}" if suffix else name


def key_error_fa(kind: str) -> str:
    return KEY_ERRORS.get(kind or "", KEY_ERRORS["unknown"])
