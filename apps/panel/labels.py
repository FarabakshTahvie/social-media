"""Persian labels for profiles, agents and key-test errors.

The database keeps slugs/kind strings (data); this module is only the UI's dictionary.
"""

PROFILE_LABELS = {
    "chat": ("گفتگوی آزمایشگاه", "برای آزمودن مدل و کلید"),
    "transcript": (
        "تبدیل صوت به متن",
        "مدل چندرسانه‌ای (Gemini) یا Whisper با endpoint رونویسی",
    ),
    "web_cleaner": ("فیلتر صفحه‌های وب", "ارزان و سریع؛ خلاصه‌ی مرتبط از صفحه"),
    "search_agent": ("پژوهشگر", "جستجو، خواندن صفحه‌ها و ساخت خلاصه‌ی پژوهش"),
    "orchestrator": ("Orchestrator", "برنامه‌ریزی، گفتگو و هماهنگی همه‌ی ایجنت‌ها؛ مدل قوی"),
    "writer": ("مقاله‌نویس", "نوشتن و ویرایش مقاله‌ی Markdown؛ مدل قوی با ابزار و vision"),
    "resume": ("رزومه‌ساز", "ویرایش رزومه‌ی شرکت با Markdown؛ مدل قوی با ابزار و vision"),
    "landing": (
        "لندینگ‌ساز",
        "نوشتن و ویرایش صفحه‌ی لندینگ سایت با Markdown؛ مدل قوی با ابزار و vision",
    ),
    "chat_agent": ("ایجنت Chat (تک‌نفره)", "یک ایجنت همه‌ی کار را می‌کند؛ مدل قوی با ابزار و vision"),
    "builder": ("سازنده و ویرایشگر اسلاید", "کد HTML و رفع خطای رندر؛ بیشترین مصرف توکن"),
    "image_agent": (
        "ایجنت تصویر",
        "جستجو، مقایسه و توصیف عکس برای اسلایدها؛ مدل ارزان با ابزار و vision",
    ),
    "skill_author": ("سازنده‌ی اسکیل", "تبدیل اسلاید خوب به قالب"),
    "image_query": ("گسترش جستجوی تصویر", "یک تماس کوچک برای هر تصویر"),
    "vision": ("انتخاب و بررسی تصویر", "انتخاب تصویر و بازبینی یکدستی اسلایدها"),
    "lead_planner": ("برنامه‌ریز مشتری‌یاب", "تولید کوئری‌های جستجوی وب برای کمپین"),
    "lead_extractor": ("استخراج‌گر مشتری‌یاب", "استخراج lead و پروژه از صفحه‌های وب"),
    "lead_judge": ("داور تکراری‌ها", "تشخیص یکسان‌بودن دو رکورد مشکوک"),
}
PROFILE_ORDER = [
    "orchestrator",
    "writer",
    "resume",
    "landing",
    "chat_agent",
    "builder",
    "image_agent",
    "search_agent",
    "vision",
    "image_query",
    "web_cleaner",
    "transcript",
    "skill_author",
    "lead_planner",
    "lead_extractor",
    "lead_judge",
    "chat",
]

AGENT_LABELS = {
    "orchestrator": "ارکستراتور",
    "writer": "مقاله‌نویس",
    "writer-search": "پژوهشگر مقاله‌نویس",
    "writer-image": "ایجنت تصویر مقاله‌نویس",
    "resume": "رزومه‌ساز",
    "resume-image": "ایجنت تصویر رزومه",
    "landing": "لندینگ‌ساز",
    "landing-image": "ایجنت تصویر لندینگ",
    "chat": "ایجنت Chat",
    "builder": "سازنده",
    "editor": "ویرایشگر",
    "image": "ایجنت تصویر",
    "research": "پژوهشگر",
    "source": "منبع",
    "image_finder": "یابنده‌ی تصویر",
    "skill_author": "سازنده‌ی اسکیل",
    "web_cleaner": "فیلتر وب",
    "transcript": "ترنسکریپت",
    "qa": "بازبین بصری",
    "leads": "مشتری‌یاب",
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


SUFFIX_FA = {
    "plan": "برنامه‌ریزی",
    "review": "بازبینی",
    "look": "پرسش بصری",
    "compare": "مقایسه‌ی بصری",
    "notes": "یادداشت بصری",
    "deck": "کل دک",
    "extract": "استخراج",
    "judge": "تشخیص تکراری",
}


def agent_label(agent: str) -> str:
    """'builder:s2' -> 'سازنده · s2'. Unknown agents keep their raw name."""
    base, _, suffix = (agent or "").partition(":")
    name = AGENT_LABELS.get(base, base or "—")
    return f"{name} · {SUFFIX_FA.get(suffix, suffix)}" if suffix else name


def key_error_fa(kind: str) -> str:
    return KEY_ERRORS.get(kind or "", KEY_ERRORS["unknown"])


SOCIAL_ERRORS = {
    "auth": "توکن نامعتبر یا منقضی است، یا آدرس پایه/پروکسی اشتباه است",
    "permission": "توکن مجوز لازم را ندارد (اینستاگرام: instagram_basic و instagram_content_publish)",
    "media": "اینستاگرام عکس را نپذیرفت یا پردازش نکرد؛ دسترسی عمومی آدرس سرور و اندازه‌ی عکس را بررسی کن",
    "chat": "کانال پیدا نشد؛ شناسه‌ی کانال را بررسی کن",
    "forbidden": "بات اجازه‌ی دسترسی به کانال ندارد",
    "not_admin": "بات ادمین کانال نیست یا اجازه‌ی ارسال پیام ندارد",
    "rate_limit": "سرویس محدودیت سرعت اعمال کرد؛ کمی بعد دوباره تلاش کن",
    "network": "اتصال به پیام‌رسان برقرار نشد؛ آدرس و شبکه را بررسی کن",
    "timeout": "پاسخی از سرور پیام‌رسان نیامد (timeout)",
    "server": "خطای سمت سرور پیام‌رسان؛ بعداً دوباره تلاش کن",
    "bad_request": "پیام‌رسان درخواست را رد کرد",
    "unknown": "خطای ناشناخته",
}


def social_error_fa(kind: str) -> str:
    return SOCIAL_ERRORS.get(kind or "", SOCIAL_ERRORS["unknown"])


SYNC_ERRORS = {
    "config": "آدرس یا توکن همگام‌سازی فرابخش تنظیم نشده است",
    "auth": "توکن همگام‌سازی رد شد (۴۰۱/۴۰۳)",
    "disabled": "API فرابخش خاموش است یا فرابخش هنوز به‌روز نشده (۴۰۴)",
    "validation": "اطلاعات ارسالی مورد تایید فرابخش نبود",
    "missing_media": "یک یا چند فایل رسانه در فرابخش پیدا نشد",
    "server": "خطای سمت سرور فرابخش",
    "network": "اتصال به فرابخش برقرار نشد",
    "timeout": "پاسخی از فرابخش نیامد (timeout)",
    "gone": "فضای کاری پروژه دیگر موجود نیست",
    "stale": "مقاله بعد از تأیید تغییر کرده است؛ دوباره «انتشار» را بزن",
    "busy": "مقاله همین الان در حال ارسال است؛ کمی بعد دوباره تلاش کن",
}


def sync_error_fa(kind: str) -> str:
    return SYNC_ERRORS.get(kind or "", "خطای ناشناخته‌ی همگام‌سازی")


TOOL_FA = {
    "fs_list": "مرور فایل‌ها",
    "fs_read": "خواندن فایل",
    "fs_write": "نوشتن فایل",
    "fs_edit": "ویرایش فایل",
    "render_slide": "رندر اسلاید",
    "contact_sheet": "نمای کلی اسلایدها",
    "look": "پرسش بصری از تصویرها",
    "view_image": "دیدن تصویر",
    "web_search": "جست‌وجوی وب",
    "read_page": "خواندن صفحه‌ی وب",
    "web_research": "پژوهش وب",
    "read_document": "خواندن سند",
    "transcribe_audio": "تبدیل صوت به متن",
    "list_slides": "فهرست اسلایدها",
    "slide_card": "بررسی اسلاید",
    "read_slide": "خواندن کد اسلاید",
    "view_slide": "دیدن اسلایدها",
    "look_slide": "پرسش یا مقایسه‌ی اسلایدها با مدل بینایی",
    "find_image": "یافتن تصویر",
    "delegate_edit": "سپردن ویرایش به ویرایشگر",
    "list_skills": "فهرست اسکیل‌ها",
    "read_skill": "خواندن اسکیل",
    "use_template": "ساخت از قالب",
    "create_skill": "ساخت اسکیل",
    "propose_skill_upgrade": "پیشنهاد ارتقای اسکیل",
    "skill_list": "فهرست فایل‌های اسکیل",
    "skill_read": "خواندن اسکیل",
    "skill_view_image": "دیدن تصویر اسکیل",
    "image_search": "جست‌وجوی تصویر",
    "asset_download": "دانلود تصویر",
    "ask_user": "پرسش از کاربر",
    "set_plan": "ثبت سناریو و طراحی",
    "request_approval": "درخواست تایید سناریو",
    "ask_image_agent": "درخواست از ایجنت تصویر",
    "ask_writer": "درخواست از مقاله‌نویس",
    "ask_researcher": "درخواست از پژوهشگر",
    "read_article": "خواندن مقاله",
    "resume_versions": "خواندن نسخه‌های رزومه",
    "landing_versions": "خواندن نسخه‌های لندینگ",
    "site_overview": "خواندن اطلاعات زنده‌ی سایت",
    "build_slides": "ساخت اسلایدها",
    "instruct_builder": "دستور به سازنده",
    "ask_builder": "پرسش از سازنده",
    "blind_qa": "بازبینی کور یکدستی",
    "search_images": "جستجوی تصویر",
    "compare_images": "مقایسه‌ی تصویرها",
    "describe_asset": "ثبت توضیح تصویر",
    "list_assets": "فهرست تصویرها",
    "list_social_accounts": "فهرست شبکه‌های اجتماعی",
    "publish_social": "آماده‌سازی پست شبکه‌های اجتماعی",
}
HINT_KEYS = (
    "path",
    "scene",
    "scenes",
    "targets",
    "id",
    "query",
    "url",
    "goal",
    "target",
    "slug",
    "request",
)


def _hint(value) -> str:
    return "، ".join(str(x) for x in value) if isinstance(value, (list, tuple)) else str(value)


def action_title(tool: str, args: dict, why: str) -> str:
    """هدفی که مدل نوشته؛ اگر ننوشته بود، نام فارسی ابزار + یک نشانه از ورودی."""
    if why:
        return why
    base = TOOL_FA.get(tool, tool)
    hint = next((_hint(args[k]) for k in HINT_KEYS if args.get(k)), "")
    return f"{base}: {hint}"[:140] if hint else base
