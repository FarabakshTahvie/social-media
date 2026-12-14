"""Image download + registry. Agents pass `asset_id`s around, never bytes or base64."""

import hashlib
import io
import ipaddress
import os
import re
import shutil
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image, ImageOps, ImageStat

from apps.workflows.models import Asset

MAX_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2400
ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class AssetError(Exception):
    """Message is shown to the model."""


def check_public_url(url: str, *, allow_private: bool = False) -> None:
    """SSRF guard: http(s) only, and the host must not resolve to a private address."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise AssetError("only http(s) image URLs are allowed")
    if allow_private:
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise AssetError(f"cannot resolve host {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise AssetError("URL points to a non-public address")


def fetch_image_bytes(url: str, *, allow_private: bool = False) -> bytes:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; slidegen/1.0)", "Accept": "image/*"}
    try:
        with httpx.Client(timeout=20, follow_redirects=False, headers=headers) as client:
            for _ in range(4):  # follow up to 3 redirects, re-validating every hop
                check_public_url(url, allow_private=allow_private)
                with client.stream("GET", url) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers["location"])
                        continue
                    if r.status_code != 200:
                        raise AssetError(f"download failed: HTTP {r.status_code}")
                    ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                    if ctype not in ALLOWED_MIME:
                        raise AssetError(f"not an image (content-type {ctype or 'unknown'})")
                    buf = io.BytesIO()
                    for chunk in r.iter_bytes():
                        buf.write(chunk)
                        if buf.tell() > MAX_BYTES:
                            raise AssetError("image too large")
                    return buf.getvalue()
    except (httpx.HTTPError, OSError) as exc:
        raise AssetError(f"network error: {type(exc).__name__}") from exc
    raise AssetError("too many redirects")


def process_image(raw: bytes) -> tuple[bytes, str, int, int, dict]:
    """Verify, normalise orientation, cap size, re-encode. Returns bytes, ext, w, h, meta."""
    try:
        Image.open(io.BytesIO(raw)).verify()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    except Exception as exc:  # noqa: BLE001
        raise AssetError("file is not a valid image") from exc
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    has_alpha = im.mode in ("RGBA", "LA", "P") and "transparency" in im.info or im.mode == "RGBA"
    out = io.BytesIO()
    if has_alpha:
        im.convert("RGBA").save(out, "PNG", optimize=True)
        ext = "png"
    else:
        im = im.convert("RGB")
        im.save(out, "JPEG", quality=88, optimize=True)
        ext = "jpg"
    rgb = im.convert("RGB")
    r, g, b = rgb.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    gray = rgb.convert("L")
    w, h = rgb.size
    third = max(h // 3, 1)
    meta = {
        "dominant_hex": f"#{r:02x}{g:02x}{b:02x}",
        "luminance": round(ImageStat.Stat(gray).mean[0] / 255, 3),
        "lum_top": round(ImageStat.Stat(gray.crop((0, 0, w, third))).mean[0] / 255, 3),
        "lum_bottom": round(ImageStat.Stat(gray.crop((0, h - third, w, h))).mean[0] / 255, 3),
    }
    return out.getvalue(), ext, w, h, meta


def register_image(
    run_id,
    root: Path,
    url: str,
    *,
    page_url: str = "",
    query: str = "",
    caption: str = "",
    alt: str = "",
    found_by: str = "",
    allow_private: bool = False,
) -> Asset:
    raw = fetch_image_bytes(url, allow_private=allow_private)
    data, ext, w, h, meta = process_image(raw)
    digest = hashlib.sha256(data).hexdigest()
    asset_id = f"img_{digest[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing  # same picture found twice -> same id
    rel = f"assets/{asset_id}.{ext}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=digest,
        mime="image/png" if ext == "png" else "image/jpeg",
        width=w,
        height=h,
        size_bytes=len(data),
        source_url=url,
        page_url=page_url,
        query=query,
        caption=caption,
        alt=alt,
        meta=meta,
        found_by=found_by,
    )


def _register_video(run_id, root: Path, upload, caption: str) -> Asset:
    asset_id = f"vid_{upload.sha256[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"assets/{asset_id}{upload.abspath().suffix.lower()}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        try:
            os.link(upload.abspath(), target)  # same disk: no second copy of a big file
        except OSError:
            shutil.copyfile(upload.abspath(), target)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=upload.sha256,
        mime=upload.mime,
        width=0,
        height=0,
        size_bytes=upload.size_bytes,
        source_url=f"https://upload.local/{upload.id}",
        caption=caption or upload.original_name,
        meta={},
        found_by="user",
    )


def register_upload(run_id, root: Path, upload, *, caption: str = "") -> Asset:
    if upload.kind == "video":
        return _register_video(run_id, root, upload, caption)
    data = upload.abspath().read_bytes()
    if upload.kind == "logo":
        ext, w, h, meta, mime = (
            "svg",
            upload.width or 512,
            upload.height or 512,
            {},
            "image/svg+xml",
        )
        m = re.search(rb'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', data)
        if m:
            w, h = int(float(m.group(1))), int(float(m.group(2)))
    else:
        data, ext, w, h, meta = process_image(data)
        mime = "image/png" if ext == "png" else "image/jpeg"
    digest = hashlib.sha256(data).hexdigest()
    asset_id = f"img_{digest[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"assets/{asset_id}.{ext}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=digest,
        mime=mime,
        width=w,
        height=h,
        size_bytes=len(data),
        source_url=f"https://upload.local/{upload.id}",
        caption=caption or upload.original_name,
        meta=meta,
        found_by="user",
    )


def image_data_url(path: Path, max_side: int = 1024) -> str:
    """Downscaled JPEG data URL for sending an image to a vision model (not for storage)."""
    import base64

    im = Image.open(path).convert("RGB")
    im.thumbnail((max_side, max_side))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
