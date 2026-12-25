"""Panel views for FaraBakhsh site sync status and article publishing."""

from django.conf import settings
from django.core.management import call_command
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST

from apps.panel.htmx import toast
from apps.panel.labels import sync_error_fa
from apps.panel.views import staff
from apps.sync import articles as sync_articles
from apps.sync.client import FarabakhshClient, SyncError
from apps.sync.models import SyncRecord
from apps.sync.tasks import enqueue, run
from apps.workflows.models import Run


def _sync_ctx():
    configured = bool(settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN)
    records = list(SyncRecord.objects.all())
    return {
        "page": "site",
        "configured": configured,
        "base_url": settings.FARABAKHSH_BASE_URL,
        "records": records,
    }


@staff
@require_GET
def site(request):
    return render(request, "panel/site.html", _sync_ctx())


@staff
@require_POST
def site_ping(request):
    try:
        with FarabakhshClient.from_settings() as client:
            data = client.ping()
        return render(
            request,
            "panel/_site_ping.html",
            {"ok": True, "data": data},
        )
    except SyncError as exc:
        return render(
            request,
            "panel/_site_ping.html",
            {"ok": False, "error": sync_error_fa(exc.kind), "detail": exc.message},
        )


@staff
@require_POST
def site_sync_all(request):
    call_command("site_sync_all")
    resp = render(request, "panel/_site_records.html", _sync_ctx())
    return toast(resp, "موارد منتشرشده در صف ارسال قرار گرفتند.", "success")


@staff
@require_POST
def site_retry(request, pk: int):
    rec = get_object_or_404(SyncRecord, pk=pk)
    rec.status = SyncRecord.Status.PENDING
    rec.fatal = False
    rec.last_error = ""
    rec.save(update_fields=["status", "fatal", "last_error", "updated_at"])
    run.delay(rec.pk)
    resp = render(request, "panel/_site_records.html", _sync_ctx())
    return toast(resp, "تلاش دوباره در صف قرار گرفت.", "info")


@staff
@require_GET
def article_publish_modal(request, pk):
    run_obj = get_object_or_404(Run, pk=pk)
    rel = (request.GET.get("path") or "").strip()
    st = sync_articles.state(run_obj, rel)
    return render(
        request,
        "panel/_article_publish_modal.html",
        {"run": run_obj, "rel": rel, "state": st},
    )


@staff
@require_POST
def article_publish(request, pk):
    run_obj = get_object_or_404(Run, pk=pk)
    rel = (request.POST.get("path") or "").strip()
    if not (settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN):
        return toast(HttpResponse(status=422), sync_error_fa("config"), "error")
    st = sync_articles.state(run_obj, rel)
    if st["problems"]:
        return toast(
            HttpResponse("مقاله آماده انتشار نیست.", status=422),
            "؛ ".join(st["problems"][:3]),
            "error",
        )
    enqueue(
        SyncRecord.Kind.ARTICLE,
        st["external_id"],
        st["content_sha"],
        {"run_id": str(run_obj.pk), "path": rel, "title": st["title"]},
    )
    resp = HttpResponse(status=204)
    return toast(resp, "مقاله در صف انتشار در سایت قرار گرفت.", "success")


@staff
@require_POST
def article_unpublish(request, pk):
    from apps.sync import article_push

    run_obj = get_object_or_404(Run, pk=pk)
    rel = (request.POST.get("path") or "").strip()
    ext_id = sync_articles.external_id(str(run_obj.pk), rel)
    try:
        article_push.unpublish_article(ext_id)
    except SyncError as exc:
        status = 409 if exc.kind == "busy" else 502
        return toast(HttpResponse(status=status), sync_error_fa(exc.kind), "error")
    return toast(HttpResponse(status=204), "مقاله از سایت برداشته شد.", "success")
