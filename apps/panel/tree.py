"""Work tree of a run (left panel) and the file preview. Reads the DB and the run's workspace only."""

import re

from django.conf import settings
from django.urls import reverse

from apps.workflows import articles, runner, uploads
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, Upload
from apps.workflows.orchestrator_chat import scene_state
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

TEXT_EXT = {".html", ".css", ".json", ".md", ".txt", ".svg"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SLIDE = re.compile(r"^slides/([a-z0-9_-]+)/([a-z0-9_-]+)\.html$")


class PreviewError(Exception):
    pass


def media_url(run: Run, rel: str) -> str:
    return f"/panel/media/{run.pk}/{rel}"


def scenario_of(run: Run) -> dict:
    sc = (run.output or {}).get("scenario") or {}
    if not sc:
        ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
        if ev:
            sc = ((ev.payload.get("payload") or [{}])[0]).get("scenario") or {}
    return sc


def slide_ids(run: Run) -> list[str]:
    root = runner.workspace_root(run.id)
    have = {p.stem for p in (root / "slides" / "main").glob("*.html")}
    have |= {p.stem for p in (root / "renders" / "main").glob("*.png")}
    order = [s["id"] for s in scenario_of(run).get("scenes", []) if s["id"] in have]
    return order + sorted(have - set(order))


def _asset_item(run: Run, a: Asset) -> dict:
    video = a.mime.startswith("video/")
    return {
        "ref": f"asset:{a.asset_id}",
        "label": (a.caption or a.asset_id)[:40],
        "icon": "film" if video else "image",
        "thumb": "" if video else media_url(run, a.path),
        "status": "",
    }


def build_tree(run: Run) -> dict:
    root = runner.workspace_root(run.id)
    ids = uploads.run_upload_ids(run)
    ups = {str(u.pk): u for u in Upload.objects.filter(pk__in=ids)}
    assets = list(Asset.objects.filter(run_id=run.pk).order_by("id"))

    inputs = [_asset_item(run, a) for a in assets if a.found_by == "user"]
    for uid in ids:
        u = ups.get(uid)
        if u and u.kind in ("audio", "document"):
            inputs.append(
                {
                    "ref": f"upload:{uid}",
                    "label": u.original_name,
                    "thumb": "",
                    "status": "",
                    "icon": "file-audio" if u.kind == "audio" else "file-text",
                }
            )
    found = [_asset_item(run, a) for a in assets if a.found_by not in ("user", "skill")]

    titles = {
        s["id"]: s.get("title") or (s.get("text") or "")[:30]
        for s in scenario_of(run).get("scenes", [])
    }
    ctx = Ctx(run.id, "panel", Workspace(root, SCOPES["orchestrator"]), {})
    slides, n_png = [], 0
    for sid in slide_ids(run):
        png = root / "renders" / "main" / f"{sid}.png"
        has_html = (root / "slides" / "main" / f"{sid}.html").exists()
        status, _ = scene_state(ctx, sid)
        n_png += png.exists()
        slides.append(
            {
                "ref": f"file:slides/main/{sid}.html"
                if has_html
                else f"file:renders/main/{sid}.png",
                "label": f"{sid} {titles.get(sid, '')}".strip(),
                "icon": "file-code",
                "status": status,
                "thumb": f"{media_url(run, f'renders/main/{sid}.png')}?v={png.stat().st_mtime_ns}"
                if png.exists()
                else "",
            }
        )

    article_items = []
    adir = root / articles.DIR
    if adir.exists():
        from apps.sync import articles as sync_articles
        from apps.sync.models import SyncRecord

        ext_ids = {
            p.relative_to(root).as_posix(): sync_articles.external_id(
                str(run.pk), p.relative_to(root).as_posix()
            )
            for p in sorted(adir.glob("*.md"))
        }
        recs = {
            r.key: r
            for r in SyncRecord.objects.filter(
                kind=SyncRecord.Kind.ARTICLE, key__in=list(ext_ids.values())
            )
        }
        for p in sorted(adir.glob("*.md")):
            rel = p.relative_to(root).as_posix()
            m = articles.meta(root, rel)
            cover = root / m["cover"] if m["cover"] else None
            rec = recs.get(ext_ids[rel])
            site_status = ""
            if rec and rec.status != SyncRecord.Status.IDLE:
                if rec.status in (SyncRecord.Status.PENDING, SyncRecord.Status.RUNNING):
                    site_status = "pending"
                elif rec.status == SyncRecord.Status.DONE:
                    current = sync_articles.content_hash(root, rel)
                    site_status = "published" if rec.content_sha == current else "outdated"
                else:
                    site_status = rec.status
            article_items.append(
                {
                    "ref": f"file:{m['path']}",
                    "label": m["title"],
                    "excerpt": m["excerpt"],
                    "words": m["words"],
                    "thumb": f"{media_url(run, m['cover'])}?v={cover.stat().st_mtime_ns}"
                    if cover
                    else "",
                    "icon": "file-text",
                    "status": "",
                    "site_status": site_status,
                }
            )

    notes = []
    for sub in ("research", "notes"):
        base = root / sub
        for p in sorted(base.rglob("*")) if base.exists() else []:
            if (
                p.is_file()
                and p.suffix.lower() in TEXT_EXT
                and "inputs" not in p.relative_to(base).parts
            ):
                notes.append(
                    {
                        "ref": f"file:{p.relative_to(root).as_posix()}",
                        "label": p.name,
                        "icon": "file-text",
                        "thumb": "",
                        "status": "",
                    }
                )
    system = [
        {
            "ref": f"file:{rel}",
            "label": rel.rsplit("/", 1)[-1],
            "icon": "file-code",
            "thumb": "",
            "status": "",
        }
        for rel in ("slide-kit/design.json", "slide-kit/design.css", "canvas.json", "manifest.json")
        if (root / rel).exists()
    ]

    groups = [
        {
            "key": "inputs",
            "label": "ورودی‌های شما",
            "icon": "paperclip",
            "grid": False,
            "open": True,
            "items": inputs,
        },
        {
            "key": "slides",
            "label": "اسلایدها",
            "icon": "layers",
            "grid": True,
            "open": True,
            "items": slides,
        },
        {
            "key": "article",
            "label": "مقاله",
            "icon": "newspaper",
            "grid": False,
            "open": True,
            "items": article_items,
        },
        {
            "key": "found",
            "label": "یافته‌های ایجنت‌ها",
            "icon": "images",
            "grid": True,
            "open": True,
            "items": found,
        },
        {
            "key": "notes",
            "label": "پژوهش و یادداشت‌ها",
            "icon": "notebook-text",
            "grid": False,
            "open": False,
            "items": notes,
        },
        {
            "key": "system",
            "label": "طراحی و تنظیمات",
            "icon": "settings-2",
            "grid": False,
            "open": False,
            "items": system,
        },
    ]
    return {
        "groups": [g for g in groups if g["items"]],
        "has_media": bool(
            found
            or any(u.kind in ("audio", "document", "image", "logo", "video") for u in ups.values())
        ),
        "has_slides": n_png > 0,
    }


def _inputs_text(run: Run, key: str) -> str:
    p = runner.workspace_root(run.id) / "research" / "inputs" / f"{key}.txt"
    return (
        p.read_text("utf-8", errors="replace")[: settings.WORKSPACE_MAX_TEXT_BYTES]
        if p.is_file()
        else ""
    )


def preview_ctx(run: Run, ref: str) -> dict:
    kind, _, key = ref.partition(":")
    root = runner.workspace_root(run.id)
    if kind == "asset":
        a = Asset.objects.filter(run_id=run.pk, asset_id=key).first()
        if not a:
            raise PreviewError("asset")
        url = media_url(run, a.path)
        if a.mime.startswith("video/"):
            return {
                "title": a.caption or a.asset_id,
                "video": url,
                "download": url,
                "meta": [("نوع", a.mime)],
            }
        return {
            "title": a.caption or a.asset_id,
            "image": url,
            "download": url,
            "source": a.page_url,
            "meta": [
                ("جست‌وجو", a.query),
                ("ابعاد", f"{a.width}×{a.height}"),
                ("یابنده", a.found_by),
            ],
        }
    if kind == "upload":
        u = (
            Upload.objects.filter(pk=key).first()
            if key in set(uploads.run_upload_ids(run))
            else None
        )
        if not u:
            raise PreviewError("upload")
        url = reverse("panel-upload-file", args=[u.pk])
        out = {"title": u.original_name, "download": url}
        if u.kind in ("image", "logo"):
            out["image"] = url
        else:
            if u.kind == "audio":
                out["audio"] = url
            out["text"], out["markdown"] = _inputs_text(run, key), True
        return out
    if kind == "file":
        ws = Workspace(root, SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES)
        try:
            real, rel = ws.resolve(key)
        except WorkspaceError as exc:
            raise PreviewError(str(exc)) from exc
        if not rel or not real.is_file():
            raise PreviewError("file")
        ext, url = real.suffix.lower(), media_url(run, rel)
        out = {"title": rel, "download": url}
        if ext in IMG_EXT:
            out["image"] = url
        elif ext in TEXT_EXT:
            out["text"] = real.read_text("utf-8", errors="replace")[
                : settings.WORKSPACE_MAX_TEXT_BYTES
            ]
            out["markdown"] = ext == ".md"
            if out["markdown"] and rel.startswith(articles.DIR + "/"):
                out["article"], out["base"] = True, media_url(run, articles.DIR + "/")
                out["article_path"] = rel
                out["run_pk"] = run.pk
                from apps.sync import articles as sync_articles
                from apps.sync.models import SyncRecord

                ext_id = sync_articles.external_id(str(run.pk), rel)
                rec = SyncRecord.objects.filter(kind=SyncRecord.Kind.ARTICLE, key=ext_id).first()
                known = rec is not None and rec.status != SyncRecord.Status.IDLE
                if not known:
                    status = ""
                elif rec.status == SyncRecord.Status.DONE:
                    current = sync_articles.content_hash(root, rel)
                    status = "published" if rec.content_sha == current else "outdated"
                elif rec.status in (SyncRecord.Status.PENDING, SyncRecord.Status.RUNNING):
                    status = "pending"
                else:
                    status = rec.status  # failed | disabled
                out["article_site_status"] = status
                out["article_is_live"] = bool(known and rec.remote_url)
        else:
            raise PreviewError("type")
        m = SLIDE.match(rel)
        if m:
            deck, scene = m.groups()
            png = root / "renders" / deck / f"{scene}.png"
            if png.exists():
                out["render"] = (
                    f"{media_url(run, f'renders/{deck}/{scene}.png')}?v={png.stat().st_mtime_ns}"
                )
            out["revisions"] = list(
                FileRevision.objects.filter(run=run, path=rel).order_by("-id")[:8]
            )
            ids = slide_ids(run)
            if scene in ids:
                i = ids.index(scene)
                out["prev"] = f"file:slides/main/{ids[i - 1]}.html" if i > 0 else ""
                out["next"] = f"file:slides/main/{ids[i + 1]}.html" if i + 1 < len(ids) else ""
        return out
    raise PreviewError("kind")
