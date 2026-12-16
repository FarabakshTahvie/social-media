from datetime import timedelta
from types import SimpleNamespace

from django.utils import timezone

from apps.leads import contacts, hashing, names, scoring, urltools


def test_url_key():
    expected = "example.com/a/b?a=1&b=2"
    urls = [
        "http://www.Example.COM/a//b/?utm_source=x&b=2&a=1&fbclid=z#frag",
        "https://example.com:443/a/b?b=2&gclid=9&a=1",
        "http://example.com:80/a/b/?a=1&b=2&mc_cid=k&igshid=1&_ga=2&spm=3",
    ]
    for u in urls:
        assert urltools.url_key(u) == expected
    assert urltools.url_key("https://example.com/") == "example.com/"
    assert urltools.url_key("https://example.com:8443/p/") == "example.com:8443/p"
    long_url = "https://example.com/" + ("x" * 600)
    k = urltools.url_key(long_url)
    assert len(k) <= 500 and "#" in k


def test_registrable_domain():
    assert urltools.registrable_domain("a.b.example.com") == "example.com"
    assert urltools.registrable_domain("x.co.ir") == "x.co.ir"
    assert urltools.registrable_domain("sub.x.ac.ir") == "x.ac.ir"
    assert urltools.same_site("https://a.b.example.com/x", "http://c.example.com/y")
    assert urltools.same_site("https://a.x.co.ir/1", "https://b.x.co.ir/2")
    assert not urltools.same_site("https://a.co.ir/1", "https://b.co.ir/2")


def test_name_key_fa():
    assert names.name_key("مهندس عليرضا كریمی") == names.name_key("علیرضا کریمی")
    assert names.name_key("شرکت مهندسی\u200cآلفا ۱۲۳") == "مهندسی آلفا 123"
    assert "ساختمانی" in names.name_key("شرکت ساختمانی پارس")
    assert "عمران" in names.name_key("گروه عمران فردا")


def test_phone_normalization():
    variants = [
        "09123456789",
        "+98 912 345 6789",
        "۰۹۱۲۳۴۵۶۷۸۹",
        "00989123456789",
    ]
    for v in variants:
        assert contacts.normalize_phone(v) == "+989123456789"
    assert contacts.normalize_phone("02188776655") == "+982188776655"
    assert contacts.normalize_phone("12345") is None
    assert contacts.normalize_phone("912") is None


def test_email_and_social_extraction():
    txt = """
    تماس: 09123456789
    ایمیل: Info@Pars-HVAC.ir و عکس icon@site.png و noreply@site.ir و example@domain.com
    سایت: https://www.pars-hvac.ir/about
    اینستاگرام: https://instagram.com/pars.hvac و https://instagram.com/p/ABC123
    تلگرام: https://t.me/parshvac_co و https://t.me/joinchat/AAA
    لینکدین: https://www.linkedin.com/company/pars-hvac/
    """
    found = contacts.extract(
        txt,
        links=[
            "https://instagram.com/pars.hvac",
            "https://instagram.com/p/ABC123",
            "https://t.me/parshvac_co",
        ],
    )
    assert "+989123456789" in found.phones
    assert found.emails == {"info@pars-hvac.ir"}
    assert "pars-hvac.ir" in found.websites
    assert "instagram.com" not in found.websites
    assert found.socials["instagram"] == {"pars.hvac"}
    assert found.socials["telegram"] == {"parshvac_co"}
    assert found.socials["linkedin"] == {"company/pars-hvac"}


def test_hashing():
    h1 = hashing.content_hash("سلام  دنیا\nLine Two")
    h2 = hashing.content_hash("سلام دنیا line   two")
    assert h1 == h2
    base = " ".join(f"کلمه{i}" for i in range(40))
    near = " ".join([f"کلمه{i}" for i in range(39)] + ["تغییرجزئی"])
    diff = " ".join(f"موضوع_دیگر_{i}" for i in range(40))
    s_base = hashing.simhash(base)
    s_near = hashing.simhash(near)
    s_diff = hashing.simhash(diff)
    assert hashing.hamming(s_base, s_near) <= 3
    assert hashing.hamming(s_base, s_diff) > 10


def test_looks_blocked_and_login():
    from apps.leads.fetcher import looks_blocked, looks_login

    assert looks_blocked("Just a moment... Checking your browser")
    assert looks_blocked("دسترسی شما محدود شده است")
    assert not looks_blocked(
        "در این مقاله درباره‌ی ربات صنعتی و چیلر توضیح می‌دهیم " + ("متن " * 400)
    )
    assert looks_login("لطفا وارد شوید تا ادامه دهید")
    assert looks_login("Sign in to continue")
    assert not looks_login("متن طولانی عادی " * 200)


def test_scoring():
    now = timezone.now()
    fresh = SimpleNamespace(stage="planning", announced_on=now.date(), first_seen_at=now)
    old = SimpleNamespace(
        stage="planning",
        announced_on=(now - timedelta(days=200)).date(),
        first_seen_at=now - timedelta(days=200),
    )
    assert scoring.score(80, {"phone", "email", "website", "instagram"}, [fresh], now) == 88
    # 0.6*100 + min(20, 10+6+4) + 20 = 100
    assert scoring.score(100, {"phone", "email", "website", "telegram"}, [fresh], now) == 100
    # old project halves stage weight: 0.6*50 + 0 + 10 = 40
    assert scoring.score(50, set(), [old], now) == 40
    # finishing=5, structure=15
    assert (
        scoring.score(
            50,
            {"phone"},
            [SimpleNamespace(stage="structure", announced_on=None, first_seen_at=now)],
            now,
        )
        == 55
    )
