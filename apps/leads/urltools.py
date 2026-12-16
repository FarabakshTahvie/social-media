import hashlib
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "yclid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "_ga",
    "spm",
}
MULTI_LABEL_IR = {
    "co.ir",
    "ac.ir",
    "gov.ir",
    "org.ir",
    "sch.ir",
    "net.ir",
    "id.ir",
}


def url_key(url: str) -> str:
    p = urlparse((url or "").strip())
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    port = p.port
    if port and not ((p.scheme == "http" and port == 80) or (p.scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"
    else:
        netloc = host

    path = p.path or "/"
    while "//" in path:
        path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"

    kept = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    kept.sort()
    query = urlencode(kept)

    out = urlunparse(("", netloc, path, "", query, ""))
    if out.startswith("//"):
        out = out[2:]
    if len(out) > 500:
        digest = hashlib.sha1(out.encode("utf-8")).hexdigest()[:10]
        out = f"{out[:480]}#{digest}"
    return out


def registrable_domain(host: str) -> str:
    h = (host or "").strip().lower().rstrip(".")
    if ":" in h:
        h = h.split(":", 1)[0]
    parts = [x for x in h.split(".") if x]
    if len(parts) <= 2:
        return ".".join(parts)
    tail2 = ".".join(parts[-2:])
    if tail2 in MULTI_LABEL_IR and len(parts) >= 3:
        return ".".join(parts[-3:])
    return tail2


def same_site(a: str, b: str) -> bool:
    ha = urlparse(a).hostname if "://" in a else a
    hb = urlparse(b).hostname if "://" in b else b
    da, db = registrable_domain(ha or ""), registrable_domain(hb or "")
    return bool(da and db and da == db)
