from pathlib import Path

from apps.workflows.render_policy import RequestCache, decide, host_allowed

ROOT = Path("/jobs/run1")
HOSTS = ["cdn.jsdelivr.net", "fonts.gstatic.com"]
PUBLIC = lambda h: True  # noqa: E731
PRIVATE = lambda h: False  # noqa: E731


def d(url, rtype="script", mode="allowlist", check=PUBLIC):
    return decide(url, rtype, root=ROOT, mode=mode, allowed_hosts=HOSTS, public_check=check)


def test_local_files_and_data_urls():
    assert d("data:image/png;base64,AA", "image").allow
    assert d((ROOT / "slides/main/s1.html").resolve().as_uri(), "document").allow
    assert d((ROOT / "assets/img_1.jpg").resolve().as_uri(), "image").allow
    assert not d(Path("/etc/passwd").resolve().as_uri(), "document").allow
    assert not d((ROOT / "../secret.txt").resolve().as_uri(), "script").allow


def test_cdn_allowlist_for_scripts_styles_fonts():
    for t in ("script", "stylesheet", "font", "fetch"):
        r = d("https://cdn.jsdelivr.net/npm/a@1.0.0/x", t)
        assert r.allow and r.remote
    assert d("https://sub.fonts.gstatic.com/a.woff2", "font").allow  # subdomains of an allowed host
    assert not d("https://evil.example/x.js").allow
    assert not d("https://notcdn.jsdelivr.net.evil.example/x.js").allow  # suffix tricks
    assert d("https://evil.example/x.js", mode="open").allow


def test_images_never_remote_not_even_from_allowed_hosts():
    r = d("https://cdn.jsdelivr.net/gh/u/r@1/a.jpg", "image")
    assert not r.allow and "local" in r.reason
    assert not d("https://cdn.jsdelivr.net/a.mp4", "media").allow
    assert not d("https://evil.example/a.png", "image", mode="open").allow


def test_private_addresses_navigations_and_modes():
    assert not d("http://127.0.0.1:8000/admin/", mode="open", check=PRIVATE).allow
    assert not d(
        "https://cdn.jsdelivr.net/npm/a@1/x.js", check=PRIVATE
    ).allow  # even allow-listed names are re-checked
    assert not d("https://cdn.jsdelivr.net/", "document").allow  # remote navigation / iframe
    assert not d("ftp://cdn.jsdelivr.net/a", "script").allow
    assert not d("https://cdn.jsdelivr.net/npm/a@1/x.js", mode="offline").allow
    assert host_allowed("A.B.fonts.gstatic.com", HOSTS)


def test_request_cache_roundtrip_and_limits(tmp_path):
    c = RequestCache(tmp_path / "cache", max_bytes=100)
    url = "https://cdn.jsdelivr.net/npm/a@1.0.0/x.js"
    assert c.get(url) is None
    assert c.put(url, 200, "application/javascript", b"console.log(1)")
    hit = c.get(url)
    assert hit["body"] == b"console.log(1)" and hit["content_type"] == "application/javascript"
    assert not c.put("https://x/y", 404, "text/plain", b"nope")  # errors are not cached
    assert not c.put("https://x/big", 200, "text/css", b"x" * 500)  # too big
    assert not c.put("https://x/page", 200, "text/html", b"<html>")  # never cache documents
