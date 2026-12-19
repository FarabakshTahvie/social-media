"""Image variant generation (WebP) and sha256 helpers for site sync."""

import hashlib
import os
import uuid
from pathlib import Path

from django.conf import settings
from PIL import Image

from .client import MediaItem

MIME_BY_EXT = {
    "webp": "image/webp",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "pdf": "application/pdf",
    "mp4": "video/mp4",
    "webm": "video/webm",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def media_item_for(path: Path, ext: str | None = None, *, sha256: str | None = None) -> MediaItem:
    path = Path(path)
    ext = (ext or path.suffix.lstrip(".")).lower()
    digest = sha256 or sha256_file(path)
    size = path.stat().st_size
    return MediaItem(
        path=path,
        sha256=digest,
        ext=ext,
        mime=MIME_BY_EXT.get(ext, "application/octet-stream"),
        size=size,
    )


def variants_dir() -> Path:
    d = Path(settings.MEDIA_ROOT) / "sync" / "variants"
    d.mkdir(parents=True, exist_ok=True)
    return d


def webp_variants(
    image_path: Path,
    widths: tuple[int, ...] = (640, 1280, 1920),
    *,
    quality: int = 80,
) -> list[dict]:
    """Generate downscaled WebP variants cached under media/sync/variants/<sha>-<w>.webp.

    Returns list of dicts sorted ascending by width:
    [{"w": ..., "h": ..., "sha256": ..., "ext": "webp", "item": MediaItem}, ...]
    """
    src = Path(image_path)
    src_sha = sha256_file(src)
    cache_root = variants_dir()
    out: list[dict] = []
    seen_w: set[int] = set()

    with Image.open(src) as orig:
        orig_w, orig_h = orig.size
        has_alpha = orig.mode in ("RGBA", "LA") or (
            orig.mode == "P" and "transparency" in orig.info
        )
        target_widths = sorted({min(orig_w, w) for w in widths if w > 0})
        for tw in target_widths:
            if tw in seen_w:
                continue
            seen_w.add(tw)
            dest = cache_root / f"{src_sha[:16]}-{tw}.webp"
            if not dest.is_file():
                im = orig.copy()
                if tw < orig_w:
                    new_h = max(1, round(orig_h * tw / orig_w))
                    im = im.resize((tw, new_h), Image.Resampling.LANCZOS)
                if has_alpha:
                    im = im.convert("RGBA")
                else:
                    im = im.convert("RGB")
                tmp = dest.with_name(f"{dest.name}.{uuid.uuid4().hex[:6]}.tmp")
                im.save(tmp, "WEBP", quality=quality, method=6)
                os.replace(tmp, dest)
            with Image.open(dest) as built:
                bw, bh = built.size
            item = media_item_for(dest, "webp")
            out.append({"w": bw, "h": bh, "sha256": item.sha256, "ext": "webp", "item": item})

    out.sort(key=lambda d: d["w"])
    return out


def image_payload(alt: str, variants: list[dict]) -> dict:
    if not variants:
        raise ValueError("variants خالی است")
    best = variants[-1]
    return {
        "alt": alt,
        "w": best["w"],
        "h": best["h"],
        "variants": [{"w": v["w"], "sha256": v["sha256"], "ext": v["ext"]} for v in variants],
    }
