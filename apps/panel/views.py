import json

from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, StepKey
from apps.panel.forms import ApiKeyForm, ServiceKeyForm, StepForm
from apps.panel.usage import summarize
from apps.services.models import ServiceKey


def staff(view):
    return staff_member_required(login_url="/admin/login/")(view)


# ---------------------------------------------------------------- playground
@staff
def playground(request):
    request.session["pg"] = []  # opening the page starts a fresh conversation
    return render(
        request,
        "panel/playground.html",
        {"page": "playground", "profiles": Profile.objects.filter(is_active=True)},
    )


@staff
@require_POST
def playground_send(request):
    text = request.POST.get("message", "").strip()
    if not text:
        return HttpResponse(status=204)
    history = request.session.get("pg", [])
    history.append({"role": "user", "content": text})
    ctx = {"user_text": text}
    try:
        res = router.generate(request.POST.get("profile", "chat"), history, agent="playground")
    except AllAttemptsFailed as e:
        history.pop()
        ctx["error"], ctx["attempts"] = (
            "همه‌ی تلاش‌ها ناموفق بود",
            json.dumps(e.attempts, ensure_ascii=False, indent=1),
        )
    except LLMError as e:
        history.pop()
        ctx["error"], ctx["attempts"] = f"{e.kind}: {e.message[:300]}", ""
    else:
        history.append({"role": "assistant", "content": res.text})
        ctx["call"] = LLMCall.objects.select_related("model", "key").get(pk=res.call_id)
        ctx["reply"] = res.text
    request.session["pg"] = history
    return render(request, "panel/_chat_turn.html", ctx)


@staff
def call_detail(request, pk):
    call = get_object_or_404(LLMCall.objects.select_related("model", "key"), pk=pk)
    dump = lambda d: json.dumps(d, ensure_ascii=False, indent=1)  # noqa: E731
    return render(
        request,
        "panel/_call_detail.html",
        {"call": call, "request_json": dump(call.request), "response_json": dump(call.response)},
    )


# ---------------------------------------------------------------------- keys
KEY_MODELS = {"llm": ApiKey, "service": ServiceKey}
KEY_FORMS = {"llm": ApiKeyForm, "service": ServiceKeyForm}


@staff
def keys(request):
    return render(
        request,
        "panel/keys.html",
        {
            "page": "keys",
            "llm_keys": ApiKey.objects.select_related("provider"),
            "service_keys": ServiceKey.objects.all(),
            "llm_form": ApiKeyForm(),
            "service_form": ServiceKeyForm(),
        },
    )


@staff
@require_POST
def key_create(request, kind):
    form = KEY_FORMS[kind](request.POST)
    if form.is_valid():
        resp = render(request, "panel/_key_row.html", {"k": form.save(), "kind": kind})
        resp["HX-Trigger"] = "key-created"  # the form listens and resets itself
        return resp
    resp = render(request, "panel/_key_form.html", {"form": form, "kind": kind})
    resp["HX-Retarget"], resp["HX-Reswap"] = f"#key-form-{kind}", "outerHTML"
    return resp


@staff
@require_POST
def key_action(request, kind, pk, action):
    key = get_object_or_404(KEY_MODELS[kind], pk=pk)
    result = None
    if action == "delete":
        key.delete()
        return HttpResponse("")
    if action == "reset":
        key.status, key.cooldown_until, key.fail_count, key.last_error = "ok", None, 0, ""
        key.save()
    elif action == "toggle":
        key.status = "ok" if key.status == "disabled" else "disabled"
        key.save()
    elif action == "test":
        result = (
            test_key(key) if kind == "llm" else {"ok": None, "error": "تست فقط برای کلید مدل‌ها"}
        )
    else:
        raise Http404
    return render(request, "panel/_key_row.html", {"k": key, "kind": kind, "result": result})


# ------------------------------------------------------------------- profiles
def _profile_ctx(profile, **extra):
    steps = []
    for s in profile.steps.select_related("model__provider").order_by("order"):
        chosen = dict(s.stepkey_set.values_list("key_id", "order"))
        provider_keys = [
            {"key": k, "pos": (chosen[k.pk] + 1) if k.pk in chosen else ""}
            for k in ApiKey.objects.filter(provider=s.model.provider)
        ]
        steps.append(
            {
                "s": s,
                "keys": provider_keys,
                "effort_warning": bool(
                    s.effort and s.model.effort_choices and s.effort not in s.model.effort_choices
                ),
                "no_effort_knob": bool(s.effort and not s.model.effort_template),
                "on_error": json.dumps(s.on_error, ensure_ascii=False) if s.on_error else "",
            }
        )
    return {
        "p": profile,
        "steps": steps,
        "models": LLMModel.objects.filter(is_active=True),
        **extra,
    }


@staff
def profiles(request):
    return render(
        request,
        "panel/profiles.html",
        {
            "page": "models",
            "profiles": Profile.objects.all(),
            "ctxs": [_profile_ctx(p) for p in Profile.objects.all()],
            "all_models": LLMModel.objects.select_related("provider"),
        },
    )


@staff
@require_POST
def profile_action(request, pk, action):
    profile = get_object_or_404(Profile, pk=pk)
    f, error = request.POST, ""
    with transaction.atomic():
        if action == "strategy":
            profile.key_strategy = f["key_strategy"]
            profile.save()
        elif action == "add_step":
            order = (
                profile.steps.order_by("-order").values_list("order", flat=True).first() or 0
            ) + 1
            ProfileStep.objects.create(
                profile=profile, order=order, model=get_object_or_404(LLMModel, pk=f["model"])
            )
        elif action == "delete_step":
            get_object_or_404(ProfileStep, pk=f["step"], profile=profile).delete()
            for i, s in enumerate(profile.steps.order_by("order"), start=1):
                ProfileStep.objects.filter(pk=s.pk).update(order=i)
        elif action in ("up", "down"):
            step = get_object_or_404(ProfileStep, pk=f["step"], profile=profile)
            other = (
                profile.steps.filter(order__lt=step.order).order_by("-order").first()
                if action == "up"
                else profile.steps.filter(order__gt=step.order).order_by("order").first()
            )
            if other:  # swap through a temporary order because (profile, order) is unique
                a, b = step.order, other.order
                ProfileStep.objects.filter(pk=step.pk).update(order=0)
                ProfileStep.objects.filter(pk=other.pk).update(order=a)
                ProfileStep.objects.filter(pk=step.pk).update(order=b)
        elif action == "save_step":
            step = get_object_or_404(ProfileStep, pk=f["step"], profile=profile)
            form = StepForm(f)
            if form.is_valid():
                step.on_error = form.cleaned_data["on_error"]
                step.effort = form.cleaned_data["effort"]
                step.max_retries_same = form.cleaned_data["max_retries_same"]
                step.timeout_s = form.cleaned_data["timeout_s"]
                step.save()
                chosen = sorted(
                    (int(f[k]), int(k.removeprefix("key_")))
                    for k in f
                    if k.startswith("key_") and f[k].strip().isdigit()
                )
                StepKey.objects.filter(step=step).delete()
                for i, (_, key_id) in enumerate(chosen):
                    StepKey.objects.create(step=step, key_id=key_id, order=i)
            else:
                error = "; ".join(e for errs in form.errors.values() for e in errs)
        else:
            raise Http404
    return render(request, "panel/_profile.html", _profile_ctx(profile, error=error))


# ---------------------------------------------------------------------- usage
@staff
def usage(request):
    return render(request, "panel/usage.html", {"page": "usage"})


@staff
def usage_table(request):
    return render(
        request,
        "panel/_usage.html",
        {"u": summarize(request.GET.get("run_id") or None, int(request.GET.get("days", 7)))},
    )
