"""Landing page panel views: versions, manual edit, site preview, publish, chats."""

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.landing import service
from apps.landing.models import LandingVersion
from apps.llm.models import Profile
from apps.panel import setup
from apps.panel.htmx import toast
from apps.panel.labels import sync_error_fa
from apps.panel.views import staff
from apps.resume import service as resume_service
from apps.sync import landing_push
from apps.sync import models as sync_models
from apps.sync import tasks as sync_tasks
from apps.sync.client import SyncError
from apps.workflows.models import Run


def _num(value) -> int | None:
    return int(value) if value and str(value).isdigit() else None


def _refuse(text: str, kind: str = "warning"):
    resp = toast(HttpResponse(status=409), text, kind)
    resp["HX-Reswap"] = "none"
    return resp


def _version(number) -> LandingVersion | None:
    if (n := _num(number)) is not None and (v := LandingVersion.objects.filter(number=n).first()):
        return v
    return service.published() or service.latest()


def _main_ctx(*, show=None) -> dict:
    return {
        "published": service.published(),
        "draft": service.draft(),
        "shown": _version(show),
        "versions": list(LandingVersion.objects.all()[:50]),
        "busy": service.chat_busy(),
        "sync_configured": bool(settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN),
        "sync_rec": sync_models.SyncRecord.objects.filter(
            kind=sync_models.SyncRecord.Kind.LANDING, key="landing"
        ).first(),
    }


def _editor_ctx(text=None, base=None) -> dict:
    cur = service.latest()
    return {
        "editor_text": text if text is not None else (cur.body if cur else service.starter()),
        "base": base if base is not None else (cur.number if cur else ""),
    }


def _readiness() -> dict:
    p = Profile.objects.filter(slug="landing", is_active=True).first()
    return {"ready": bool(p) and setup.profile_ready(p)[0]}


def _chats_ctx() -> dict:
    return {"chats": list(Run.objects.filter(workflow="landing")[:20]), **_readiness()}


def _images_ctx() -> dict:
    return {"rows": resume_service.image_rows()}


def _reply(request, text: str = "", kind: str = "success", *, show=None, images: bool = False):
    ctx = _main_ctx(show=show)
    if images:
        ctx.update(_images_ctx())
    tpl = "panel/_landing_oob.html" if images else "panel/_landing_main.html"
    resp = render(request, tpl, ctx)
    return toast(resp, text, kind) if text else resp


@staff
def landing(request):
    ctx = _main_ctx(show=request.GET.get("v"))
    ctx.update(page="landing", **_chats_ctx(), **_images_ctx(), **_editor_ctx())
    return render(request, "panel/landing.html", ctx)


@staff
def landing_main(request):
    return _reply(request, show=request.GET.get("v"))


@staff
@require_POST
def landing_version_action(request, number, action):
    try:
        if action == "approve":
            v = service.publish(number)
            sync_tasks.enqueue(sync_models.SyncRecord.Kind.LANDING, "landing", v.sha256)
            return _reply(
                request, f"نسخه‌ی {v.number} لندینگ منتشر شد و در صف ارسال است", show=v.number
            )
        if action == "reject":
            service.reject(number, request.POST.get("feedback", ""))
            return _reply(request, "پیش‌نویس رد شد", "info")
        if action == "restore":
            v = service.restore(number)
            return _reply(
                request,
                f"نسخه‌ی {number} به‌عنوان پیش‌نویس {v.number} برگشت",
                show=v.number,
                images=True,
            )
        if action == "delete":
            service.delete_version(number)
            return _reply(request, f"نسخه‌ی {number} حذف شد", "info", images=True)
    except service.LandingError as exc:
        return _refuse(str(exc))
    raise Http404


@staff
@require_POST
def landing_preview(request, number):
    v = LandingVersion.objects.filter(number=number).first()
    if v is None:
        raise Http404
    try:
        res = landing_push.preview_landing(v)
    except SyncError as exc:
        return _refuse(sync_error_fa(exc.kind), "error")
    url = res.get("url", "")
    resp = render(
        request,
        "panel/_landing_preview_link.html",
        {"url": url, "expires_at": res.get("expires_at", "")},
    )
    return toast(resp, "لینک پیش‌نمایش موقت آماده شد", "success")


@staff
@require_POST
def landing_sync_now(request):
    pub = service.published()
    if pub is None:
        return _refuse("نسخه‌ی منتشرشده‌ای نیست", "warning")
    sync_tasks.enqueue(sync_models.SyncRecord.Kind.LANDING, "landing", pub.sha256)
    return _reply(request, "ارسال لندینگ به سایت در صف قرار گرفت", "success")


@staff
@require_POST
def landing_save(request):
    text, base = request.POST.get("body", ""), request.POST.get("base", "")
    note = request.POST.get("note", "").strip()[:200]
    try:
        v = service.save_manual(text, _num(base), note)
    except service.LintError as exc:
        ctx = {**_editor_ctx(text, base), "problems": exc.problems}
        return render(request, "panel/_landing_editor.html", ctx)
    except service.LandingError as exc:
        return render(
            request, "panel/_landing_editor.html", {**_editor_ctx(text, base), "error": str(exc)}
        )
    ctx = {**_editor_ctx(), **_main_ctx(show=v.number), **_images_ctx(), "oob": True}
    resp = render(request, "panel/_landing_editor.html", ctx)
    return toast(resp, f"پیش‌نویس نسخه‌ی {v.number} ساخته شد", "success")


@staff
@require_POST
def landing_chat_new(request):
    if not _readiness()["ready"]:
        return _refuse(
            "پروفایل «لندینگ‌ساز» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار", "error"
        )
    run = service.new_chat()
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
@require_POST
def landing_chat_delete(request, pk):
    try:
        service.delete_chat(pk)
    except service.LandingError as exc:
        return _refuse(str(exc))
    return toast(render(request, "panel/_landing_chats.html", _chats_ctx()), "گفتگو حذف شد", "info")
