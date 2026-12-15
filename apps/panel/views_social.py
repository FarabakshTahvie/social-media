"""Social networks page (settings) and the actions of the publish preview card."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.panel import labels
from apps.panel.forms import TelegramAccountForm
from apps.panel.htmx import toast
from apps.panel.views import _flow_response, staff
from apps.social import publish, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import runner
from apps.workflows.models import Run, RunMessage

TG = SocialAccount.Platform.TELEGRAM
CARD = "panel/_social_telegram.html"


def _account() -> SocialAccount | None:
    return SocialAccount.objects.filter(platform=TG).first()


def _ctx(form=None, result=None) -> dict:
    acc = _account()
    if form is None:
        form = TelegramAccountForm(
            initial={
                "channel_id": acc.channel_id if acc else "",
                "base_url": acc.base_url if acc else "",
            },
            has_token=bool(acc and acc.token),
        )
    return {"account": acc, "form": form, "result": result}


@staff
def social(request):
    return render(request, "panel/social.html", {"page": "social", **_ctx()})


@staff
@require_POST
def telegram_save(request):
    acc = _account()
    form = TelegramAccountForm(request.POST, has_token=bool(acc and acc.token))
    if not form.is_valid():
        return render(request, CARD, _ctx(form=form))
    acc = acc or SocialAccount(platform=TG)
    acc.channel_id = form.cleaned_data["channel_id"]
    acc.base_url = form.cleaned_data["base_url"]
    if form.cleaned_data["token"]:
        acc.token = form.cleaned_data["token"]
    acc.save()
    return toast(render(request, CARD, _ctx()), "تنظیمات تلگرام ذخیره شد", "success")


@staff
@require_POST
def telegram_test(request):
    acc = _account()
    if not acc or not acc.token or not acc.channel_id:
        return toast(HttpResponse(status=422), "اول توکن و شناسه‌ی کانال را ذخیره کن", "error")
    result = telegram.test_connection(acc)
    if not result["ok"]:
        result["fa_error"] = labels.social_error_fa(result.get("kind", ""))
    return render(request, CARD, _ctx(result=result))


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
    _tell_orchestrator(run, publish.approved_message(post))
    return toast(_flow_response(request, run, force=True), "پست در کانال منتشر شد", "success")


@staff
@require_POST
def publish_reject(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    feedback = request.POST.get("feedback", "").strip()[:500]
    if publish.reject(post_id, run.pk, feedback) is None:
        return _refuse("این پست منتظر تایید نیست")
    _tell_orchestrator(run, publish.rejected_message(feedback))
    return toast(_flow_response(request, run, force=True), "پیش‌نمایش رد شد", "info")
