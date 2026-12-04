import json
import mimetypes
import re

from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, StepKey
from apps.panel.forms import ApiKeyForm, ServiceKeyForm, StepForm
from apps.panel.usage import summarize
from apps.services.models import ServiceKey
from apps.workflows import registry, runner, skills
from apps.workflows.models import Run, RunEvent, RunMessage, Skill, SkillVersion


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


# ----------------------------------------------------------------------- runs
@staff
def runs(request):
    return render(
        request,
        "panel/runs.html",
        {"page": "runs", "runs": Run.objects.all()[:50], "workflows": sorted(_workflows())},
    )


def _workflows():
    from apps.workflows import graphs  # noqa: F401

    return registry.WORKFLOWS


@staff
@require_POST
def run_create(request):
    try:
        data = json.loads(request.POST.get("input") or "{}")
    except json.JSONDecodeError as exc:
        return HttpResponse(f'<div class="alert alert-error">JSON نامعتبر: {exc.msg}</div>')
    run = Run.objects.create(
        workflow=request.POST["workflow"],
        title=request.POST.get("title", ""),
        input=data,
        token_budget=request.POST.get("token_budget") or None,
    )
    runner.start(run.id)
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
def run_detail(request, pk):
    run = get_object_or_404(Run, pk=pk)
    return render(
        request,
        "panel/run_detail.html",
        {
            "page": "runs",
            "run": run,
            "usage": summarize(run_id=run.pk)["total"],
            "messages": run.messages.all(),
            "can_chat": run.status == Run.Status.DONE and "scenario" in (run.output or {}),
        },
    )


def _events_ctx(run, after: int):
    run.refresh_from_db()
    events = list(RunEvent.objects.filter(run=run, id__gt=after)[:300])
    calls = {
        c.pk: c
        for c in LLMCall.objects.filter(
            pk__in=[e.llm_call_id for e in events if e.llm_call_id]
        ).select_related("model", "key")
    }
    for e in events:
        e.llm = calls.get(e.llm_call_id)
    interrupt, interrupt_json, interrupt_kind, interrupt_images = None, "", "", []
    if run.status == Run.Status.WAITING:
        interrupt = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
        payload = ((interrupt.payload.get("payload") or [{}])[0]) if interrupt else {}
        interrupt_kind = payload.get("kind", "")
        interrupt_images = payload.get("images", [])
        shown = {
            k: v for k, v in payload.items() if k != "images"
        }  # pictures are shown as pictures
        interrupt_json = json.dumps(shown, ensure_ascii=False, indent=1)
    return {
        "run": run,
        "events": events,
        "after": events[-1].id if events else after,
        "interrupt": interrupt,
        "interrupt_json": interrupt_json,
        "interrupt_kind": interrupt_kind,
        "interrupt_images": interrupt_images,
        "usage": summarize(run_id=run.pk)["total"],
        "polling": run.status in (Run.Status.QUEUED, Run.Status.RUNNING) or run.busy,
    }


@staff
def run_events(request, pk):
    run = get_object_or_404(Run, pk=pk)
    return render(request, "panel/_events.html", _events_ctx(run, int(request.GET.get("after", 0))))


@staff
@require_POST
def run_resume(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.status != Run.Status.WAITING:
        return HttpResponse('<div id="slot"></div>', status=409)
    value = {"approved": request.POST.get("decision") == "approve"}
    if request.POST.get("scenario", "").strip():
        try:
            value["scenario"] = json.loads(request.POST["scenario"])
        except json.JSONDecodeError as exc:
            return HttpResponse(
                f'<div id="slot" class="alert alert-error">JSON نامعتبر: {exc.msg}</div>'
            )
    runner.start(run.id, resume=value)
    return render(
        request,
        "panel/_events.html",
        {**_events_ctx(run, int(request.POST.get("after", 0))), "polling": True},
    )


@staff
@require_POST
def run_cancel(request, pk):
    Run.objects.filter(pk=pk).exclude(status__in=["done", "failed"]).update(status="cancelled")
    return HttpResponse(status=204)


def _last_event_id(run) -> int:
    return (
        RunEvent.objects.filter(run=run).order_by("-id").values_list("id", flat=True).first() or 0
    )


@staff
@require_POST
def run_chat(request, pk):
    run = get_object_or_404(Run, pk=pk)
    text = request.POST.get("message", "").strip()
    if not text:
        return HttpResponse(status=204)
    if run.busy or run.status != Run.Status.DONE:
        return HttpResponse(
            '<div id="chat-slot" class="alert alert-warning">اجرا هنوز مشغول است.</div>', status=409
        )
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=pk).update(busy=True)  # set before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return render(
        request, "panel/_chat_post.html", {"run": run, "m": msg, "event_after": _last_event_id(run)}
    )


@staff
def run_chat_poll(request, pk):
    run = get_object_or_404(Run, pk=pk)
    after = int(request.GET.get("after", 0))
    new = list(run.messages.filter(id__gt=after))
    last = new[-1].id if new else after
    pending = run.busy or (new and new[-1].role == "user")
    return render(
        request,
        "panel/_chat_poll.html",
        {"run": run, "new": new, "after": last, "pending": pending},
    )


# ---------------------------------------------------------------------- skills
def _skill_ctx(sk: Skill, **extra):
    versions = list(sk.versions.all())
    cur = sk.current()
    templates = cur or (versions[0] if versions else None)
    return {
        "sk": sk,
        "versions": versions,
        "templates": templates.manifest.get("templates", []) if templates else [],
        **extra,
    }


@staff
def skills_page(request):
    return render(
        request,
        "panel/skills.html",
        {"page": "skills", "items": [_skill_ctx(s) for s in Skill.objects.all()]},
    )


@staff
@require_POST
def skill_version_action(request, slug, number, action):
    version = get_object_or_404(SkillVersion, skill__slug=slug, number=number)
    error = ""
    try:
        if action not in ("approved", "rejected"):
            raise Http404
        skills.set_status(version, action)
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(version.skill, error=error))


@staff
@require_POST
def skill_logo_upload(request, slug):
    skill = get_object_or_404(Skill, slug=slug)
    f, error = request.FILES.get("file"), ""
    key, name, template = (
        request.POST.get("key", "").strip(),
        request.POST.get("name", "").strip(),
        request.POST.get("template", ""),
    )
    try:
        if not f or not re.fullmatch(r"[a-z0-9_]{1,30}", key) or not name:
            raise skills.SkillError(
                "file, a key like acme_corp (a-z 0-9 _) and a name are required"
            )
        if f.size > 5_000_000:
            raise skills.SkillError("logo is larger than 5 MB")
        ops = [
            {"op": "add_asset", "key": key, "filename": f.name, "bytes": f.read(), "label": name}
        ]
        if template:
            ops.append(
                {
                    "op": "append_data",
                    "template": template,
                    "path": "logos",
                    "value": {"key": key, "name": name},
                }
            )
        skills.new_version(skill, ops, f"logo added in the panel: {name}")
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(skill, error=error))


@staff
def skill_file(request, slug, number, path):
    try:
        real = skills.safe_file(slug, number, path)
    except skills.SkillError as exc:
        raise Http404 from exc
    resp = FileResponse(
        open(real, "rb"),
        content_type=mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; sandbox"  # an SVG opened directly runs nothing
    )
    return resp
