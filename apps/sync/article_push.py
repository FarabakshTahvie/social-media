"""Push and unpublish articles on FaraBakhsh."""

from apps.workflows.models import Run

from . import articles as sync_articles
from .client import FarabakhshClient, SyncError
from .models import SyncRecord


def push_article(rec: SyncRecord, *, client: FarabakhshClient | None = None) -> dict:
    run_id = (rec.meta or {}).get("run_id")
    rel = (rec.meta or {}).get("path")
    run_obj = Run.objects.filter(pk=run_id).first() if run_id else None
    if run_obj is None or not rel:
        raise SyncError("gone", "فضای کاری مقاله دیگر موجود نیست")

    st = sync_articles.state(run_obj, rel)
    if not st["exists"]:
        raise SyncError("gone", "فایل مقاله در فضای کاری پروژه دیگر نیست")
    # Only the version the user approved may go out (retries and "sync all" included).
    if st["content_sha"] != rec.wanted_sha:
        raise SyncError("stale", "مقاله بعد از تأیید تغییر کرده است")
    if st["problems"]:
        raise SyncError("validation", "؛ ".join(st["problems"][:3]))

    own_client = client is None
    cli = client or FarabakhshClient.from_settings()
    try:
        items = list(st["media_by_sha"].values())
        missing = cli.missing(items)
        for it in items:
            if it.sha256 in missing:
                cli.put_media(it)
        payload = {
            "external_id": st["external_id"],
            "content_sha": st["content_sha"],
            "title": st["title"],
            "excerpt": st["excerpt"],
            "body_html": st["body_html"],
            "word_count": st["word_count"],
            "cover": st["cover"],
            "media": [{"sha256": it.sha256, "ext": it.ext} for it in items],
        }
        return cli.post_json("articles/", payload)
    finally:
        if own_client:
            cli.close()


def unpublish_article(ext_id: str, *, client: FarabakhshClient | None = None) -> dict:
    records = SyncRecord.objects.filter(kind=SyncRecord.Kind.ARTICLE, key=ext_id)
    previous = records.first()
    if previous:
        # Leave the queue first, atomically, so that a queued sync.run can no longer claim it.
        taken = records.exclude(status=SyncRecord.Status.RUNNING).update(
            status=SyncRecord.Status.IDLE
        )
        if not taken:
            raise SyncError("busy", "مقاله در حال ارسال است")

    own_client = client is None
    cli = None
    try:
        cli = client or FarabakhshClient.from_settings()
        try:
            res = cli.post_json(f"articles/{ext_id}/unpublish/", {})
        except SyncError as exc:
            # "never reached the site" is success; any other 404 means the API itself is off
            if not (exc.status == 404 and (exc.payload or {}).get("code") == "not_found"):
                raise
            res = {}
    except Exception:
        if previous:
            records.filter(status=SyncRecord.Status.IDLE).update(status=previous.status)
        raise
    finally:
        if own_client and cli is not None:
            cli.close()

    # filter on IDLE: a publish pressed while we were waiting must survive
    records.filter(status=SyncRecord.Status.IDLE).update(
        fatal=False,
        last_error="",
        next_attempt_at=None,
        content_sha="",
        wanted_sha="",
        remote_url="",
        meta={"unpublished": True},
    )
    return res
