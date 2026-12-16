from apps.leads.models import ProfileType

IRAN_PROVINCES = [
    "آذربایجان شرقی",
    "آذربایجان غربی",
    "اردبیل",
    "اصفهان",
    "البرز",
    "ایلام",
    "بوشهر",
    "تهران",
    "چهارمحال و بختیاری",
    "خراسان جنوبی",
    "خراسان رضوی",
    "خراسان شمالی",
    "خوزستان",
    "زنجان",
    "سمنان",
    "سیستان و بلوچستان",
    "فارس",
    "قزوین",
    "قم",
    "کردستان",
    "کرمان",
    "کرمانشاه",
    "کهگیلویه و بویراحمد",
    "گلستان",
    "گیلان",
    "لرستان",
    "مازندران",
    "مرکزی",
    "هرمزگان",
    "همدان",
    "یزد",
]

DEFAULT_TYPES = [
    {
        "slug": "engineer",
        "name": "مهندس / معمار / طراح",
        "description": "فرد فنی: مهندس، معمار، طراح",
        "fields": [
            {"key": "specialty", "label": "تخصص", "kind": "str"},
            {"key": "license_grade", "label": "پایه پروانه", "kind": "str"},
            {"key": "employer", "label": "محل کار / کارفرما", "kind": "str"},
            {"key": "experience_years", "label": "سابقه کار (سال)", "kind": "int"},
            {"key": "notable_projects", "label": "پروژه‌های شاخص", "kind": "list"},
        ],
    },
    {
        "slug": "contractor",
        "name": "پیمانکار",
        "description": "پیمانکار اجرایی یا تاسیسات",
        "fields": [
            {"key": "contractor_grade", "label": "رتبه پیمانکاری", "kind": "str"},
            {"key": "specialties", "label": "تخصص‌ها", "kind": "list"},
            {"key": "cities", "label": "شهرهای فعالیت", "kind": "list"},
            {"key": "notable_projects", "label": "پروژه‌های شاخص", "kind": "list"},
        ],
    },
    {
        "slug": "company",
        "name": "شرکت / سازنده / مشاور",
        "description": "شرکت، سازنده، مشاور",
        "fields": [
            {"key": "field", "label": "زمینه فعالیت", "kind": "str"},
            {"key": "size", "label": "اندازه شرکت", "kind": "str"},
            {"key": "cities", "label": "شهرهای فعالیت", "kind": "list"},
            {"key": "notable_projects", "label": "پروژه‌های شاخص", "kind": "list"},
            {"key": "role_in_projects", "label": "نقش در پروژه‌ها", "kind": "str"},
        ],
    },
]


def ensure():
    for entry in DEFAULT_TYPES:
        ProfileType.objects.get_or_create(
            slug=entry["slug"],
            defaults={
                "name": entry["name"],
                "description": entry["description"],
                "fields": entry["fields"],
            },
        )
