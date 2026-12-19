"""Company resume (rules 56-58 of CLAUDE.md): the page, versions, manual edit, picture library, previews, PDF, chats."""

import re
from pathlib import Path

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.llm.models import Profile
from apps.panel import setup
from apps.panel.htmx import toast
from apps.panel.views import staff
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.sync import models as sync_models
from apps.sync import tasks as sync_tasks
from apps.workflows import uploads
from apps.workflows.guards import failure_text
from apps.workflows.models import Run

KEY = re.compile(r"[0-9a-f]{24}")
PAGE_NAME = re.compile(r"(?:\d{1,3}|thumb)\.jpg")


def _num(value) -> int | None:
    return int(value) if value and str(value).isdigit() else None


def _refuse(text: str, kind: str = "warning"):
    resp = toast(HttpResponse(status=409), text, kind)
    resp["HX-Reswap"] = "none"  # a 409 body would otherwise replace the swap target
    return resp


def _version(number) -> ResumeVersion | None:
    if (n := _num(number)) is not None and (v := ResumeVersion.objects.filter(number=n).first()):
        return v
    return service.published() or service.latest()


def _main_ctx(*, show=None, theme=None) -> dict:
    from django.conf import settings

    theme = theme if theme in kit.THEMES else service.default_theme()
    return {
        "published": service.published(),
        "draft": service.draft(),
        "shown": _version(show),
        "theme": theme,
        "default_theme": service.default_theme(),
        "themes": kit.THEMES,
        "versions": list(ResumeVersion.objects.all()[:50]),
        "busy": service.chat_busy(),
        "sync_configured": bool(settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN),
        "sync_rec": sync_models.SyncRecord.objects.filter(
            kind=sync_models.SyncRecord.Kind.RESUME, key="resume"
        ).first(),
    }


def _editor_ctx(text=None, base=None) -> dict:
    cur = service.latest()
    return {
        "editor_text": text if text is not None else (cur.body if cur else service.starter()),
        "base": base if base is not None else (cur.number if cur else ""),
    }


def _readiness() -> dict:
    p = Profile.objects.filter(slug="resume", is_active=True).first()
    return {"ready": bool(p) and setup.profile_ready(p)[0]}


def _chats_ctx() -> dict:
    return {"chats": list(Run.objects.filter(workflow="resume")[:20]), **_readiness()}


def _images_ctx() -> dict:
    return {"rows": service.image_rows()}


def _reply(request, text: str = "", kind: str = "success", *, show=None, theme=None, images=False):
    """The main block. images=True also refreshes the picture library (what is 'used' just changed)."""
    ctx = _main_ctx(show=show, theme=theme)
    if images:
        ctx.update(_images_ctx())
    template = "panel/_resume_oob.html" if images else "panel/_resume_main.html"
    resp = render(request, template, ctx)
    return toast(resp, text, kind) if text else resp


@staff
def resume(request):
    service.ensure_seed()
    ctx = _main_ctx(show=request.GET.get("v"), theme=request.GET.get("theme"))
    ctx.update(page="resume", **_chats_ctx(), **_images_ctx(), **_editor_ctx())
    return render(request, "panel/resume.html", ctx)


@staff
def resume_main(request):
    service.ensure_seed()
    return _reply(request, show=request.GET.get("v"), theme=request.GET.get("theme"))


def _target(request) -> tuple[ResumeVersion, str]:
    version = _version(request.GET.get("v"))
    theme = request.GET.get("theme") or service.default_theme()
    if version is None or theme not in kit.THEMES:
        raise Http404
    return version, theme


@staff
def resume_preview(request):
    """The resume as page pictures (the real PDF layout). The block shows the reason when the build fails."""
    version, theme = _target(request)
    try:
        key, pages = service.build(version, theme)
    except Exception as exc:  # noqa: BLE001  (the block must show the reason, not stay empty)
        ctx = {"error": failure_text(exc, "resume preview"), "v": version.number, "theme": theme}
        return render(request, "panel/_resume_preview.html", ctx)
    names = [f"{n}.jpg" for n in range(1, pages + 1)]
    return render(request, "panel/_resume_preview.html", {"key": key, "names": names})


@staff
def resume_thumb(request):
    """Cover of the resume in one theme (card of the theme picker)."""
    version, theme = _target(request)
    try:
        key, _ = service.build(version, theme)
    except Exception as exc:  # noqa: BLE001
        failure_text(exc, "resume thumb")
        return HttpResponse(status=502)
    resp = FileResponse(open(kit.pages_dir() / key / "thumb.jpg", "rb"), content_type="image/jpeg")
    resp["Cache-Control"] = "private, max-age=600"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
def resume_page(request, key, name):
    if not (KEY.fullmatch(key) and PAGE_NAME.fullmatch(name)):
        raise Http404
    path = kit.pages_dir() / key / name
    if not path.is_file():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type="image/jpeg")
    resp["Cache-Control"] = (
        "private, max-age=31536000, immutable"  # the key is the hash of what it shows
    )
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
def resume_pdf(request):
    """Only a download. The preview is page pictures: a PDF in an <iframe> is grabbed by download managers."""
    service.ensure_seed()
    version, theme = _target(request)
    try:
        path = service.pdf_for(version, theme)
    except Exception as exc:  # noqa: BLE001
        return HttpResponse(
            f"ساخت PDF ناموفق بود:\n{failure_text(exc, 'resume pdf')}",
            status=502,
            content_type="text/plain; charset=utf-8",
        )
    resp = FileResponse(
        open(path, "rb"),
        content_type="application/pdf",
        as_attachment=True,
        filename=f"farabakhsh-resume-v{version.number}-{theme}.pdf",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_theme(request):
    try:
        service.set_default_theme(request.POST.get("theme", ""))
    except service.ResumeError as exc:
        return _refuse(str(exc), "error")
    pub = service.published()
    if pub is not None:
        sync_tasks.enqueue(sync_models.SyncRecord.Kind.RESUME, "resume", pub.sha256)
    return _reply(
        request,
        "قالب پیش‌فرض عوض شد",
        show=request.POST.get("v"),
        theme=request.POST.get("theme"),
    )


@staff
@require_POST
def resume_sync_now(request):
    pub = service.published()
    if pub is None:
        return _refuse("نسخه‌ی منتشرشده‌ای نیست", "warning")
    sync_tasks.enqueue(sync_models.SyncRecord.Kind.RESUME, "resume", pub.sha256)
    return _reply(request, "ارسال رزومه به سایت در صف قرار گرفت", "success")


@staff
@require_POST
def resume_version_action(request, number, action):
    try:
        if action == "approve":
            v = service.publish(number)
            sync_tasks.enqueue(sync_models.SyncRecord.Kind.RESUME, "resume", v.sha256)
            return _reply(request, f"نسخه‌ی {v.number} منتشر شد", show=v.number)
        if action == "reject":
            service.reject(number, request.POST.get("feedback", ""))
            return _reply(request, "پیش‌نویس رد شد", "info")
        if action == "restore":
            v = service.restore(number)
            msg = f"نسخه‌ی {number} به‌عنوان پیش‌نویس تازه (نسخه‌ی {v.number}) برگشت"
            return _reply(request, msg, show=v.number, images=True)
        if action == "delete":
            service.delete_version(number)
            return _reply(request, f"نسخه‌ی {number} حذف شد", "info", images=True)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    raise Http404


@staff
@require_POST
def resume_save(request):
    text, base = request.POST.get("body", ""), request.POST.get("base", "")
    note = request.POST.get("note", "").strip()[:200]
    try:
        v = service.save_manual(text, _num(base), note)
    except service.LintError as exc:
        ctx = {**_editor_ctx(text, base), "problems": exc.problems}
        return render(request, "panel/_resume_editor.html", ctx)
    except service.ResumeError as exc:
        return render(
            request, "panel/_resume_editor.html", {**_editor_ctx(text, base), "error": str(exc)}
        )
    ctx = {**_editor_ctx(), **_main_ctx(show=v.number), **_images_ctx(), "oob": True}
    resp = render(request, "panel/_resume_editor.html", ctx)
    return toast(resp, f"پیش‌نویس نسخه‌ی {v.number} ساخته شد", "success")


@staff
@require_POST
def resume_image_upload(request):
    added, errors = 0, []
    for f in request.FILES.getlist("file")[:10]:
        if f.size > uploads.MAX_IMAGE:
            errors.append(f"{f.name}: بزرگ‌تر از ۱۵ مگابایت")
            continue
        try:
            service.add_image(f.read(), caption=Path(f.name).stem)
        except service.ResumeError as exc:
            errors.append(f"{f.name}: {exc}")
        else:
            added += 1
    resp = render(request, "panel/_resume_images.html", _images_ctx())
    text = f"{added} تصویر اضافه شد" + (("؛ ردشد: " + "؛ ".join(errors[:2])) if errors else "")
    kind = "error" if not added else ("warning" if errors else "success")
    return toast(resp, text, kind)


@staff
@require_POST
def resume_image_delete(request, asset_id):
    try:
        service.delete_image(asset_id)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    return toast(
        render(request, "panel/_resume_images.html", _images_ctx()), "تصویر حذف شد", "info"
    )


@staff
@require_POST
def resume_images_prune(request):
    try:
        n = service.delete_unused_images()
    except service.ResumeError as exc:
        return _refuse(str(exc))
    text = f"{n} تصویر بی‌استفاده حذف شد" if n else "تصویر بی‌استفاده‌ای نبود"
    return toast(render(request, "panel/_resume_images.html", _images_ctx()), text, "info")


@staff
def resume_image(request, asset_id):
    im = get_object_or_404(ResumeImage, asset_id=asset_id)
    path = service.image_path(im)
    if not path.is_file():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type=im.mime)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_chat_new(request):
    if not _readiness()["ready"]:
        return _refuse(
            "پروفایل «رزومه‌ساز» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار", "error"
        )
    run = service.new_chat()
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
@require_POST
def resume_chat_delete(request, pk):
    try:
        service.delete_chat(pk)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    return toast(render(request, "panel/_resume_chats.html", _chats_ctx()), "گفتگو حذف شد", "info")
