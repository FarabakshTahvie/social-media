import re
import unicodedata

from rapidfuzz import fuzz

FUZZY_SAME = 92
FUZZY_MAYBE = 80
FOCUS_FUZZY = 85

_DIACRITICS = re.compile(r"[\u064B-\u065F\u0670\u0640]")
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_TITLES = {
    "مهندس",
    "دکتر",
    "آقای",
    "خانم",
    "جناب",
    "سرکار",
    "شرکت",
    "موسسه",
    "مؤسسه",
    "گروه",
    "eng",
    "dr",
    "co",
    "ltd",
    "inc",
    "company",
}


def norm_fa(text: str) -> str:
    s = unicodedata.normalize("NFKC", text or "")
    s = s.replace("ي", "ی").replace("ك", "ک").replace("ة", "ه")
    s = _DIACRITICS.sub("", s)
    s = s.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    s = s.translate(_DIGITS).lower()
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


def name_key(text: str) -> str:
    tokens = [t for t in norm_fa(text).split() if t not in _TITLES]
    return " ".join(tokens)


def ratio(a: str, b: str) -> float:
    ka, kb = name_key(a), name_key(b)
    if not ka or not kb:
        return 0.0
    ta, tb = ka.split(), kb.split()
    if len(ta) < 2 or len(tb) < 2:
        return 100.0 if ka == kb else 0.0
    return float(fuzz.token_set_ratio(ka, kb))
