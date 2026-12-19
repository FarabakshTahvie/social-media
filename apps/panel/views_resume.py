"""Company resume (rules 56-58 of CLAUDE.md): the page, versions, manual edit, picture library, PDF, chats."""

from pathlib import Path

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from apps.llm.models import Profile
from apps.panel import setup
from apps.panel.htmx import toast
from apps.panel.views import staff
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.workflows import uploads
from apps.workflows.guards import failure_text
from apps.workflows.models import Run


def _num(value) -> int | None:
    return int(value) if value and str(value).isdigit() else None


def _refuse(text: str, kind: str = "warning"):
    resp = toast(HttpResponse(status=409), text, kind)
    resp["HX-Reswap"] = "none"  # a 409 body would otherwise replace the swap target
    return resp


def _version(number) -> ResumeVersion | None:
    if (n := _num(number)) is not None:
        return ResumeVersion.objects.filter(number=n).first()
    return service.published() or service.latest()


def _main_ctx(*, show=None, theme=None) -> dict:
    theme = theme if theme in kit.THEMES else service.default_theme()
    shown = _version(show)
    return {
        "published": service.published(),
        "draft": service.draft(),
        "shown": shown,
        "theme": theme,
        "default_theme": service.default_theme(),
        "themes": kit.THEMES,
        "versions": list(ResumeVersion.objects.all()[:50]),
        "busy": service.chat_busy(),
    }


def _editor_ctx(text=None, base=None) -> dict:
    cur = service.latest()
    return {
        "editor_text": text if text is not None else (cur.body if cur else ""),
        "base": base if base is not None else (cur.number if cur else ""),
    }


def _readiness() -> dict:
    p = Profile.objects.filter(slug="resume", is_active=True).first()
    return {"ready": bool(p) and setup.profile_ready(p)[0]}


def _reply(request, text: str = "", kind: str = "success", *, show=None, theme=None):
    resp = render(request, "panel/_resume_main.html", _main_ctx(show=show, theme=theme))
    return toast(resp, text, kind) if text else resp


@staff
def resume(request):
    service.ensure_seed()
    ctx = _main_ctx(show=request.GET.get("v"), theme=request.GET.get("theme"))
    ctx.update(
        page="resume",
        chats=list(Run.objects.filter(workflow="resume")[:20]),
        images=list(ResumeImage.objects.all()),
        **_editor_ctx(),
        **_readiness(),
    )
    return render(request, "panel/resume.html", ctx)


@staff
def resume_main(request):
    service.ensure_seed()
    return _reply(request, show=request.GET.get("v"), theme=request.GET.get("theme"))


@staff
@xframe_options_sameorigin  # the preview is this site's own PDF inside an <iframe>
def resume_pdf(request):
    service.ensure_seed()
    version = _version(request.GET.get("v"))
    theme = request.GET.get("theme") or service.default_theme()
    if version is None or theme not in kit.THEMES:
        raise Http404
    try:
        path = service.pdf_for(version, theme)
    except Exception as exc:  # noqa: BLE001  (an iframe must show the reason, not a blank page)
        return HttpResponse(
            f"ساخت PDF ناموفق بود:\n{failure_text(exc, 'resume pdf')}",
            status=502,
            content_type="text/plain; charset=utf-8",
        )
    resp = FileResponse(
        open(path, "rb"),
        content_type="application/pdf",
        as_attachment=request.GET.get("download") == "1",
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
    return _reply(
        request,
        "قالب پیش‌فرض عوض شد",
        show=request.POST.get("v"),
        theme=request.POST.get("theme"),
    )


@staff
@require_POST
def resume_version_action(request, number, action):
    try:
        if action == "approve":
            v = service.publish(number)
            return _reply(request, f"نسخه‌ی {v.number} منتشر شد", show=v.number)
        if action == "reject":
            service.reject(number, request.POST.get("feedback", ""))
            return _reply(request, "پیش‌نویس رد شد", "info")
        if action == "restore":
            v = service.restore(number)
            return _reply(
                request,
                f"نسخه‌ی {number} به‌عنوان پیش‌نویس تازه (نسخه‌ی {v.number}) برگشت",
                show=v.number,
            )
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
    ctx = {**_editor_ctx(), **_main_ctx(show=v.number), "oob": True}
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
    resp = render(request, "panel/_resume_images.html", {"images": list(ResumeImage.objects.all())})
    text = f"{added} تصویر اضافه شد" + (("؛ ردشد: " + "؛ ".join(errors[:2])) if errors else "")
    kind = "error" if not added else ("warning" if errors else "success")
    return toast(resp, text, kind)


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
