"""Push the published company resume (all 5 themes) to FaraBakhsh."""

from django.utils import timezone

from apps.resume import kit, service

from .client import FarabakhshClient, MediaItem, Skip, SyncError
from .media import media_item_for


def _bundle_items(bundle: dict) -> list[MediaItem]:
    items = [media_item_for(bundle["pdf"]["path"], "pdf", sha256=bundle["pdf"]["sha256"])]
    items.append(media_item_for(bundle["thumb"]["path"], "webp", sha256=bundle["thumb"]["sha256"]))
    for p in bundle["pages"]:
        items.append(media_item_for(p["path"], "webp", sha256=p["sha256"]))
    return items


def push_resume(rec=None, *, client: FarabakhshClient | None = None) -> dict:
    v = service.published()
    if v is None:
        raise Skip("نسخه‌ی منتشرشده‌ای نیست")

    own_client = client is None
    cli = client or FarabakhshClient.from_settings()
    try:
        meta, _ = kit.split_frontmatter(v.body)
        themes_payload = {}
        items: list[MediaItem] = []
        by_sha: dict[str, MediaItem] = {}

        for tid, tinfo in kit.THEMES.items():
            b = service.public_bundle(v, tid)
            themes_payload[tid] = {
                "name": tinfo["name"],
                "pdf": {"sha256": b["pdf"]["sha256"], "size": b["pdf"]["size"]},
                "thumb": {
                    "sha256": b["thumb"]["sha256"],
                    "w": b["thumb"]["w"],
                    "h": b["thumb"]["h"],
                },
                "pages": [{"sha256": p["sha256"], "w": p["w"], "h": p["h"]} for p in b["pages"]],
            }
            for it in _bundle_items(b):
                if it.sha256 not in by_sha:
                    by_sha[it.sha256] = it
                    items.append(it)

        missing = cli.missing(items)
        for it in items:
            if it.sha256 in missing:
                cli.put_media(it)

        payload = {
            "version_sha": v.sha256,
            "version_number": v.number,
            "title": str(meta.get("title") or kit.company().get("name") or "رزومه"),
            "subtitle": str(meta.get("subtitle") or ""),
            "default_theme": service.default_theme(),
            "published_at": (v.decided_at or timezone.now()).isoformat(),
            "themes": themes_payload,
        }
        try:
            return cli.post_json("resume/", payload)
        except SyncError as exc:
            if exc.kind != "missing_media":
                raise
            retry_shas = set((exc.payload or {}).get("missing") or [])
            for sha in retry_shas:
                if sha in by_sha:
                    cli.put_media(by_sha[sha])
            return cli.post_json("resume/", payload)
    finally:
        if own_client:
            cli.close()
