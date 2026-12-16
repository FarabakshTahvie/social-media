import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

import phonenumbers

from apps.leads.names import norm_fa

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
_BAD_EMAIL_LOCAL = {"example", "noreply", "no-reply", "donotreply"}
_SOCIAL_HOSTS = {
    "instagram.com",
    "www.instagram.com",
    "instagr.am",
    "t.me",
    "telegram.me",
    "telegram.dog",
    "linkedin.com",
    "www.linkedin.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "aparat.com",
    "youtube.com",
    "youtu.be",
}
_RESERVED_IG = {"p", "reel", "reels", "explore", "stories", "accounts", "tv"}
_RESERVED_TG = {"s", "joinchat", "addstickers", "share", "proxy"}
_RESERVED_LI = {"in", "company", "school", "showcase", "pub"}


@dataclass
class Found:
    phones: set[str] = field(default_factory=set)
    emails: set[str] = field(default_factory=set)
    websites: set[str] = field(default_factory=set)
    socials: dict[str, set[str]] = field(
        default_factory=lambda: {"instagram": set(), "telegram": set(), "linkedin": set()}
    )


def to_ascii_digits(text: str) -> str:
    return (text or "").translate(_DIGITS)


def normalize_phone(raw: str) -> str | None:
    txt = to_ascii_digits(raw).strip()
    if not txt:
        return None
    for m in phonenumbers.PhoneNumberMatcher(txt, "IR", leniency=phonenumbers.Leniency.VALID):
        return phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.E164)
    return None


def _extract_phones(text: str) -> set[str]:
    txt = to_ascii_digits(text)
    out: set[str] = set()
    for m in phonenumbers.PhoneNumberMatcher(txt, "IR", leniency=phonenumbers.Leniency.VALID):
        out.add(phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.E164))
    return out


def _normalize_email(raw: str) -> str | None:
    em = (raw or "").strip().lower()
    if not _EMAIL_RE.fullmatch(em):
        return None
    local, _, domain = em.partition("@")
    if local in _BAD_EMAIL_LOCAL or domain.endswith(_IMAGE_EXTS):
        return None
    return em


def _host_no_www(url_or_host: str) -> str:
    raw = (url_or_host or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    host = (urlparse(raw).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _social_handle(kind: str, raw: str) -> str | None:
    s = (raw or "").strip()
    if not s:
        return None
    if s.startswith("@") and "/" not in s:
        handle = s[1:].lower().strip("/")
        return handle if len(handle) >= 2 else None
    if "://" not in s and "." not in s.split("/")[0]:
        handle = s.lstrip("@").lower().strip("/")
        return handle if handle and "/" not in handle else None
    if "://" not in s:
        s = "https://" + s
    p = urlparse(s)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    parts = [x for x in p.path.split("/") if x]
    if not parts:
        return None
    if kind == "instagram" and host in ("instagram.com", "instagr.am"):
        h = parts[0].lower()
        return None if h in _RESERVED_IG or h.startswith("@") and len(h) < 2 else h.lstrip("@")
    if kind == "telegram" and host in ("t.me", "telegram.me", "telegram.dog"):
        h = parts[0].lower()
        if h in _RESERVED_TG or h.startswith("+"):
            return None
        return h.lstrip("@")
    if kind == "linkedin" and host == "linkedin.com":
        if len(parts) < 2 or parts[0].lower() not in ("in", "company"):
            return None
        slug = parts[1].lower()
        return None if slug in _RESERVED_LI else f"{parts[0].lower()}/{slug}"
    return None


def normalize_identifier(kind: str, raw: str) -> str | None:
    if kind == "phone":
        return normalize_phone(raw)
    if kind == "email":
        return _normalize_email(raw)
    if kind == "website":
        h = _host_no_www(raw)
        if not h or "." not in h or h in _SOCIAL_HOSTS or f"www.{h}" in _SOCIAL_HOSTS:
            return None
        return h
    if kind in ("instagram", "telegram", "linkedin"):
        return _social_handle(kind, raw)
    return None


def extract(text: str, links: list[str] | None = None) -> Found:
    found = Found()
    clean_text = to_ascii_digits(text or "")
    found.phones = _extract_phones(clean_text)
    for m in _EMAIL_RE.findall(clean_text):
        if em := _normalize_email(m):
            found.emails.add(em)
    for raw in [*(links or []), *re.findall(r"https?://[^\s<>\"')\]]+", clean_text)]:
        for k in ("instagram", "telegram", "linkedin"):
            if h := _social_handle(k, raw):
                found.socials[k].add(h)
        if w := normalize_identifier("website", raw):
            found.websites.add(w)
    # support bare @handle mentions near social keywords only if explicit URL not present?
    _ = norm_fa  # keep module linkage explicit if needed
    return found
