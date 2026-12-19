"""Push and preview landing page versions on FaraBakhsh."""

from apps.landing import kit, service
from apps.resume import service as resume_service
from apps.sync.client import FarabakhshClient, Skip, SyncError


def _prepare_payload(version, cli: FarabakhshClient) -> dict:
    parsed = kit.parse(version.body)
    doc, items = kit.to_site_doc(parsed, resume_service.image_map())
    by_sha = {it.sha256: it for it in items}
    missing = cli.missing(items)
    for it in items:
        if it.sha256 in missing:
            cli.put_media(it)
    return {
        "version_number": version.number,
        "doc_sha": version.sha256,
        "doc": doc,
        "_by_sha": by_sha,
    }


def push_landing(rec=None, *, client: FarabakhshClient | None = None) -> dict:
    v = service.published()
    if v is None:
        raise Skip("نسخه‌ی منتشرشده‌ای برای لندینگ نیست")
    own = client is None
    cli = client or FarabakhshClient.from_settings()
    try:
        prepared = _prepare_payload(v, cli)
        by_sha = prepared.pop("_by_sha")
        try:
            return cli.post_json("landing/", prepared)
        except SyncError as exc:
            if exc.kind != "missing_media":
                raise
            for sha in set((exc.payload or {}).get("missing") or []):
                if sha in by_sha:
                    cli.put_media(by_sha[sha])
            return cli.post_json("landing/", prepared)
    finally:
        if own:
            cli.close()


def preview_landing(version, *, client: FarabakhshClient | None = None) -> dict:
    own = client is None
    cli = client or FarabakhshClient.from_settings()
    try:
        prepared = _prepare_payload(version, cli)
        by_sha = prepared.pop("_by_sha")
        try:
            return cli.post_json("landing/preview/", prepared)
        except SyncError as exc:
            if exc.kind != "missing_media":
                raise
            for sha in set((exc.payload or {}).get("missing") or []):
                if sha in by_sha:
                    cli.put_media(by_sha[sha])
            return cli.post_json("landing/preview/", prepared)
    finally:
        if own:
            cli.close()
