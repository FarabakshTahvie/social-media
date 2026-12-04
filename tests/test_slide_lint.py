from apps.workflows.slide_lint import lint_slide

HOSTS = ["cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com", "fonts.gstatic.com"]
KNOWN = {"assets/img_ab12cd34.jpg"}
RTL = '<html lang="fa" dir="rtl">'


def lint(html, network="allowlist"):
    return lint_slide(html, KNOWN, allowed_hosts=HOSTS, network=network)


def test_ok_local_everything():
    assert (
        lint(
            f'{RTL}<link rel="stylesheet" href="../../slide-kit/base.css"><img src="../../assets/img_ab12cd34.jpg"></html>'
        )
        == []
    )


def test_cdn_libraries_and_fonts_are_allowed_when_pinned():
    ok = (
        f'{RTL}<link href="https://fonts.googleapis.com/css2?family=Vazirmatn" rel="stylesheet">'
        '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>'
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>'
        "<script>new Chart(document.body, {})</script>"
        "<style>@font-face{font-family:V;src:url(https://fonts.gstatic.com/s/v/v1/a.woff2)}</style></html>"
    )
    assert lint(ok) == []


def test_unpinned_and_unknown_hosts_are_flagged():
    assert any(
        "pin an exact version" in i
        for i in lint('<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>')
    )
    assert any(
        "pin an exact version" in i
        for i in lint('<script src="https://cdn.jsdelivr.net/npm/chart.js@latest/x.js"></script>')
    )
    assert any(
        "not allowed" in i for i in lint('<script src="https://evil.example/x.js"></script>')
    )
    assert any(
        "use https" in i
        for i in lint('<script src="http://cdn.jsdelivr.net/npm/a@1.0.0/x.js"></script>')
    )
    assert any(
        "not allowed" in i
        for i in lint('<style>@import url("https://evil.example/a.css");</style>')
    )
    assert (
        lint('<script src="https://evil.example/x.js"></script>', network="open") == []
    )  # open mode: any host
    assert any(
        "network is off" in i
        for i in lint(
            '<script src="https://cdn.jsdelivr.net/npm/a@1.0.0/x.js"></script>', network="offline"
        )
    )


def test_images_must_be_local_even_from_an_allowed_cdn():
    for bad in [
        '<img src="https://cdn.jsdelivr.net/gh/u/r@1/a.jpg">',
        '<div style="background:url(https://cdn.jsdelivr.net/npm/p@1/photo.jpg)"></div>',
        "<style>.a{background-image:url(//fonts.gstatic.com/x.png)}</style>",
    ]:
        assert any("local" in i for i in lint(bad)), bad
    assert any("unknown asset" in i for i in lint('<img src="assets/img_zzzz.jpg">'))
    assert any("not under assets/" in i for i in lint('<img src="logo.png">'))
    assert lint('<img src="data:image/png;base64,AAAA">') == []


def test_iframes_and_rtl():
    assert any("iframe" in i for i in lint("<iframe src='a'></iframe>"))
    assert any('dir="rtl"' in i for i in lint('<html lang="fa"><body></body></html>'))
