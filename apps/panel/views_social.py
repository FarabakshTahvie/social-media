"""Social networks page (settings) and the actions of the publish preview card."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.panel import labels
from apps.panel.forms_social import (
    BaleAccountForm,
    EitaaAccountForm,
    InstagramAccountForm,
    RubikaAccountForm,
    TelegramAccountForm,
)
from apps.panel.htmx import toast
from apps.panel.views import _flow_response, staff
from apps.social import bale, eitaa, instagram, publish, rubika, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import runner
from apps.workflows.models import Run, RunMessage

PLATFORMS = {
    SocialAccount.Platform.TELEGRAM: {
        "form_class": TelegramAccountForm,
        "module": telegram,
        "template": "panel/_social_telegram.html",
        "name": "تلگرام",
    },
    SocialAccount.Platform.BALE: {
        "form_class": BaleAccountForm,
        "module": bale,
        "template": "panel/_social_bale.html",
        "name": "بله",
    },
    SocialAccount.Platform.RUBIKA: {
        "form_class": RubikaAccountForm,
        "module": rubika,
        "template": "panel/_social_rubika.html",
        "name": "روبیکا",
    },
    SocialAccount.Platform.EITAA: {
        "form_class": EitaaAccountForm,
        "module": eitaa,
        "template": "panel/_social_eitaa.html",
        "name": "ایتا",
    },
    SocialAccount.Platform.INSTAGRAM: {
        "form_class": InstagramAccountForm,
        "module": instagram,
        "template": "panel/_social_instagram.html",
        "name": "اینستاگرام",
    },
}


def _account(platform: str = SocialAccount.Platform.TELEGRAM) -> SocialAccount | None:
    return SocialAccount.objects.filter(platform=platform).first()


def _ctx(platform: str = SocialAccount.Platform.TELEGRAM, form=None, result=None) -> dict:
    acc = _account(platform)
    cfg = PLATFORMS[platform]
    if form is None:
        form = cfg["form_class"](
            initial={
                "channel_id": acc.channel_id if acc else "",
                "base_url": acc.base_url if acc else "",
            },
            has_token=bool(acc and acc.token),
        )
    return {"platform": platform, "account": acc, "form": form, "result": result}


@staff
def social(request):
    ctx = {"page": "social"}
    for p in PLATFORMS:
        acc = _account(p)
        ctx[f"{p}_account"] = acc
        ctx[f"{p}_form"] = PLATFORMS[p]["form_class"](
            initial={
                "channel_id": acc.channel_id if acc else "",
                "base_url": acc.base_url if acc else "",
            },
            has_token=bool(acc and acc.token),
        )
    return render(request, "panel/social.html", ctx)


def _messenger_save(request, platform: str):
    acc = _account(platform)
    cfg = PLATFORMS[platform]
    form = cfg["form_class"](request.POST, has_token=bool(acc and acc.token))
    if not form.is_valid():
        return render(request, cfg["template"], _ctx(platform, form=form))
    acc = acc or SocialAccount(platform=platform)
    acc.channel_id = form.cleaned_data["channel_id"]
    acc.base_url = form.cleaned_data["base_url"]
    if form.cleaned_data["token"]:
        acc.token = form.cleaned_data["token"]
    acc.save()
    return toast(
        render(request, cfg["template"], _ctx(platform)),
        f"تنظیمات {cfg['name']} ذخیره شد",
        "success",
    )


def _messenger_test(request, platform: str):
    acc = _account(platform)
    cfg = PLATFORMS[platform]
    if not acc or not acc.token or not acc.channel_id:
        return toast(HttpResponse(status=422), "اول توکن و شناسه‌ی کانال را ذخیره کن", "error")
    result = cfg["module"].test_connection(acc)
    if not result["ok"]:
        result["fa_error"] = labels.social_error_fa(result.get("kind", ""))
    return render(request, cfg["template"], _ctx(platform, result=result))


@staff
@require_POST
def telegram_save(request):
    return _messenger_save(request, SocialAccount.Platform.TELEGRAM)


@staff
@require_POST
def telegram_test(request):
    return _messenger_test(request, SocialAccount.Platform.TELEGRAM)


@staff
@require_POST
def bale_save(request):
    return _messenger_save(request, SocialAccount.Platform.BALE)


@staff
@require_POST
def bale_test(request):
    return _messenger_test(request, SocialAccount.Platform.BALE)


@staff
@require_POST
def rubika_save(request):
    return _messenger_save(request, SocialAccount.Platform.RUBIKA)


@staff
@require_POST
def rubika_test(request):
    return _messenger_test(request, SocialAccount.Platform.RUBIKA)


@staff
@require_POST
def eitaa_save(request):
    return _messenger_save(request, SocialAccount.Platform.EITAA)


@staff
@require_POST
def eitaa_test(request):
    return _messenger_test(request, SocialAccount.Platform.EITAA)


@staff
@require_POST
def instagram_save(request):
    return _messenger_save(request, SocialAccount.Platform.INSTAGRAM)


@staff
@require_POST
def instagram_test(request):
    return _messenger_test(request, SocialAccount.Platform.INSTAGRAM)


# ------------------------------------------------------------ preview card actions
def _refuse(text: str):
    return toast(HttpResponse(status=409), text, "warning")


def _open_run(pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    return run, bool(run.busy or run.status != Run.Status.DONE)


def _tell_orchestrator(run, text: str) -> None:
    """The user's decision becomes one message of the Orchestrator's own conversation."""
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=run.pk).update(busy=True)  # before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)


def _report_if_done(run) -> None:
    """When no post waits any more, tell the agent ONCE what the user decided on every network."""
    if text := publish.take_report(run.pk):
        _tell_orchestrator(run, text)


@staff
@require_POST
def publish_approve(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    post = publish.claim(post_id, run.pk)
    if post is None:
        return _refuse("این پست منتظر تایید نیست یا در حال انتشار است")
    post = publish.send(post)
    if post.status != SocialPost.Status.SENT:
        return toast(
            _flow_response(request, run, force=True),
            "انتشار ناموفق بود؛ دلیل روی کارت نوشته شده است",
            "error",
        )
    _report_if_done(run)
    return toast(
        _flow_response(request, run, force=True),
        f"پست در {post.get_platform_display()} منتشر شد",
        "success",
    )


@staff
@require_POST
def publish_reject(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    feedback = request.POST.get("feedback", "").strip()[:500]
    if publish.reject(post_id, run.pk, feedback) is None:
        return _refuse("این پست منتظر تایید نیست")
    _report_if_done(run)
    return toast(_flow_response(request, run, force=True), "پیش‌نمایش رد شد", "info")
