import json
import mimetypes
import re
import shutil
import tempfile
import uuid
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.db.models import Count, Max
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.leads import service as leads_service
from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import (
    ApiKey,
    LLMCall,
    LLMModel,
    Profile,
    ProfileStep,
    Provider,
    StepKey,
)
from apps.panel import chat, labels, setup
from apps.panel import flow as flow_mod
from apps.panel import tree as tree_mod
from apps.panel.forms import ApiKeyForm, ServiceKeyForm, StepForm
from apps.panel.htmx import toast
from apps.panel.models import ChatMessage, ChatThread
from apps.panel.usage import summarize
from apps.services import seed as services_seed
from apps.services.keytest import test_service_key
from apps.services.models import ServiceConfig, ServiceKey
from apps.social import publish as social_publish
from apps.sync import articles as sync_articles
from apps.workflows import assets as workflow_assets
from apps.workflows import (
    documents,
    orchestrate,
    render_config,
    runner,
    skill_runtime,
    skills,
    solo,
    threads,
    tools_inputs,
    uploads,
)
from apps.workflows.assets import AssetError
from apps.workflows.contracts import CANVAS_PRESETS, ScenarioPackage
from apps.workflows.models import (
    Asset,
    FileRevision,
    RenderCDN,
    RenderSettings,
    Run,
    RunEvent,
    RunMessage,
    Skill,
    SkillBinding,
    SkillVersion,
    Upload,
)


def staff(view):
    return staff_member_required(login_url="/admin/login/")(view)


# ---------------------------------------------------------------- lab (model playground)
@staff
def playground(request):
    return redirect("panel-lab")


def _call(msg):
    if not msg.llm_call_id:
        return None
    return LLMCall.objects.select_related("model", "key").filter(pk=msg.llm_call_id).first()


def _lab_context_meter(thread: ChatThread) -> dict:
    st = chat.cache_state(thread.pk, agent="lab")
    if not st:
        return {"tokens": 0, "window": None, "pct": 0}
    win = st.get("context_window") or 0
    pct = min(100, round(st["tokens"] * 100 / win)) if win else 0
    return {"tokens": st["tokens"], "window": win, "pct": pct}


def _lab_profiles(show_all: bool, current: str | None = None):
    qs = Profile.objects.filter(is_active=True)
    if not show_all:
        allowed = set(settings.LAB_PROFILES)
        if current:
            allowed.add(current)
        qs = qs.filter(slug__in=allowed)
    return qs


def _decorate_lab_messages(thread: ChatThread):
    msgs = list(thread.messages.all())
    call_ids = [m.llm_call_id for m in msgs if m.llm_call_id]
    calls = {
        c.pk: c for c in LLMCall.objects.select_related("model", "key").filter(pk__in=call_ids)
    }
    upload_ids = [uid for m in msgs for uid in (m.attachments or [])]
    ups = {str(u.pk): u for u in Upload.objects.filter(pk__in=upload_ids)}
    turns = []
    for m in msgs:
        turns.append(
            {
                "m": m,
                "call": calls.get(m.llm_call_id),
                "uploads": [ups[i] for i in (m.attachments or []) if i in ups],
            }
        )
    return turns


def _lab_page_ctx(request, thread: ChatThread | None = None):
    show_all = request.GET.get("all") == "1"
    threads = list(ChatThread.objects.all()[:60])
    draft = request.session.pop("lab_draft", "") if thread else ""
    turns = _decorate_lab_messages(thread) if thread else []
    locked = bool(turns)
    current_prof = thread.profile if thread else "chat"
    return {
        "page": "lab",
        "threads": threads,
        "thread": thread,
        "turns": turns,
        "locked": locked,
        "show_all": show_all,
        "profiles": _lab_profiles(show_all, current_prof),
        "draft": draft,
        "meter": _lab_context_meter(thread) if thread else {"tokens": 0, "window": None, "pct": 0},
    }


@staff
def lab(request):
    threads = list(ChatThread.objects.all()[:1])
    if threads and not request.GET.get("new"):
        return redirect("panel-lab-thread", pk=threads[0].pk)
    return render(request, "panel/lab.html", _lab_page_ctx(request, None))


@staff
@require_POST
def lab_new(request):
    profile = request.POST.get("profile", "chat").strip() or "chat"
    if not Profile.objects.filter(slug=profile, is_active=True).exists():
        profile = "chat"
    draft = request.POST.get("draft", "").strip()
    if draft:
        request.session["lab_draft"] = draft
    t = ChatThread.objects.create(profile=profile)
    url = reverse("panel-lab-thread", args=[t.pk])
    if request.htmx:
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = url
        return resp
    return redirect(url)


@staff
def lab_thread(request, pk):
    thread = get_object_or_404(ChatThread, pk=pk)
    return render(request, "panel/lab.html", _lab_page_ctx(request, thread))


@staff
@require_POST
def lab_rename(request, pk):
    thread = get_object_or_404(ChatThread, pk=pk)
    title = request.POST.get("title", "").strip()[:200]
    if title:
        thread.title = title
        thread.save(update_fields=["title", "updated_at"])
    if request.htmx:
        return render(
            request,
            "panel/_lab_thread_item.html",
            {"t": thread, "active_id": pk},
        )
    return redirect("panel-lab-thread", pk=pk)


@staff
@require_POST
def lab_delete(request, pk):
    thread = get_object_or_404(ChatThread, pk=pk)
    thread.delete()
    if request.htmx:
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = reverse("panel-lab")
        return resp
    return redirect("panel-lab")


@staff
@require_POST
def lab_send(request, pk):
    thread = get_object_or_404(ChatThread, pk=pk)
    text = request.POST.get("message", "").strip()
    ids = [i for i in request.POST.getlist("upload") if i]
    if not text and not ids:
        return HttpResponse(status=204)
    if not thread.messages.exists():
        req_profile = request.POST.get("profile", "").strip()
        if req_profile and Profile.objects.filter(slug=req_profile, is_active=True).exists():
            if req_profile != thread.profile:
                thread.profile = req_profile
                thread.save(update_fields=["profile", "updated_at"])
    order = {i: n for n, i in enumerate(ids)}
    uploads_qs = Upload.objects.filter(pk__in=ids) if ids else Upload.objects.none()
    uploads_list = sorted(uploads_qs, key=lambda u: order[str(u.pk)])
    used = sum(len(m.attachments or []) for m in thread.messages.all())
    if used + len(uploads_list) > chat.MAX_ATTACHMENTS:
        return toast(
            HttpResponse(status=422),
            f"هر گفتگو حداکثر {chat.MAX_ATTACHMENTS} پیوست دارد؛ گفتگوی تازه شروع کن",
            "error",
        )
    if problem := chat.capability_problem(thread.profile, uploads_list):
        return toast(HttpResponse(status=422), problem, "error")
    if not request.POST.get("confirm_stale"):
        st = chat.cache_state(thread.pk, agent="lab")
        if st and st["stale"]:
            resp = render(
                request,
                "panel/_stale_modal.html",
                {
                    "st": st,
                    "post_url": request.path,
                    "target": "#log",
                    "swap": "beforeend scroll:bottom",
                    "new_url": reverse("panel-lab-new"),
                    "profile": thread.profile,
                    "fields": {"message": text, "upload": ids, "confirm_stale": "1"},
                },
            )
            resp["HX-Retarget"], resp["HX-Reswap"] = "#modal-slot", "innerHTML"
            return resp
    user_msg = ChatMessage.objects.create(
        thread=thread,
        role="user",
        content=text,
        attachments=[str(u.pk) for u in uploads_list],
    )
    if not thread.title:
        thread.title = (text or (uploads_list[0].original_name if uploads_list else ""))[:50]
        thread.save(update_fields=["title", "updated_at"])
    try:
        res = router.generate(
            thread.profile, chat.build_messages(thread), run_id=thread.pk, agent="lab"
        )
    except (AllAttemptsFailed, LLMError) as exc:
        detail = (
            json.dumps(exc.attempts, ensure_ascii=False, indent=1)
            if isinstance(exc, AllAttemptsFailed)
            else f"{exc.kind}: {exc.message[:300]}"
        )
        bot = ChatMessage.objects.create(thread=thread, role="assistant", error=detail)
    else:
        bot = ChatMessage.objects.create(
            thread=thread, role="assistant", content=res.text, llm_call_id=res.call_id
        )
    thread.save(update_fields=["updated_at"])
    return render(
        request,
        "panel/_lab_turn.html",
        {
            "thread": thread,
            "user": user_msg,
            "user_uploads": uploads_list,
            "bot": bot,
            "call": _call(bot),
            "meter": _lab_context_meter(thread),
        },
    )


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


def _provider_groups():
    groups = []
    for pr in Provider.objects.prefetch_related("keys").order_by("id"):
        groups.append(
            {
                "provider": pr,
                "keys": list(pr.keys.all()),
                "missing_base_url": pr.kind == Provider.Kind.OPENAI_COMPAT and not pr.base_url,
                "form": ApiKeyForm(initial={"provider": pr.pk}),
            }
        )
    return groups


def _service_groups():
    by_svc: dict[str, list[ServiceKey]] = {s: [] for s, _ in ServiceKey.Service.choices}
    for k in ServiceKey.objects.all():
        by_svc.setdefault(k.service, []).append(k)
    configs = {c.slug: c for c in ServiceConfig.objects.all()}
    defaults = {d["slug"]: d for d in services_seed.SERVICES}
    out = []
    for svc, _ in ServiceKey.Service.choices:
        cfg = configs.get(svc)
        if cfg is None and svc in defaults:
            cfg = ServiceConfig(slug=svc, name=defaults[svc]["name"], base_url="")
        out.append(
            {
                "service": svc,
                "label": "Tavily (جستجوی وب)"
                if svc == "tavily"
                else "Firecrawl (تصویر و خواندن صفحه)",
                "config": cfg,
                "keys": by_svc.get(svc, []),
                "form": ServiceKeyForm(initial={"service": svc}),
            }
        )
    return out


@staff
def keys(request):
    return render(
        request,
        "panel/keys.html",
        {
            "page": "keys",
            "provider_groups": _provider_groups(),
            "service_groups": _service_groups(),
        },
    )


@staff
@require_POST
def provider_base_url(request, pk):
    pr = get_object_or_404(Provider, pk=pk)
    url = request.POST.get("base_url", "").strip()
    pr.base_url = url
    pr.save(update_fields=["base_url"])
    resp = render(
        request,
        "panel/_provider_card.html",
        {
            "g": {
                "provider": pr,
                "keys": list(pr.keys.all()),
                "missing_base_url": pr.kind == Provider.Kind.OPENAI_COMPAT and not pr.base_url,
                "form": ApiKeyForm(initial={"provider": pr.pk}),
            }
        },
    )
    return toast(resp, "آدرس API ذخیره شد", "success")


@staff
@require_POST
def service_base_url(request, slug):
    defaults = {d["slug"]: d for d in services_seed.SERVICES}
    if slug not in defaults and not ServiceConfig.objects.filter(slug=slug).exists():
        raise Http404
    cfg, _ = ServiceConfig.objects.get_or_create(
        slug=slug,
        defaults={"name": defaults.get(slug, {}).get("name", slug), "base_url": ""},
    )
    url = request.POST.get("base_url", "").strip()
    if url and not re.fullmatch(r"https?://[^\s]+", url):
        return toast(HttpResponse(status=422), "آدرس باید با http:// یا https:// شروع شود", "error")
    cfg.base_url = url
    cfg.save(update_fields=["base_url"])
    return toast(HttpResponse(status=204), "آدرس سرویس ذخیره شد", "success")


@staff
@require_POST
def key_create(request, kind):
    form = KEY_FORMS[kind](request.POST)
    group_id = request.POST.get("group_id", "")
    if form.is_valid():
        k = form.save()
        resp = render(request, "panel/_key_row.html", {"k": k, "kind": kind, "just_created": True})
        resp["HX-Trigger"] = "key-created"  # the form listens and resets itself
        return resp
    resp = render(
        request,
        "panel/_key_form.html",
        {"form": form, "kind": kind, "group_id": group_id},
    )
    target = f"#key-form-{kind}-{group_id}" if group_id else f"#key-form-{kind}"
    resp["HX-Retarget"], resp["HX-Reswap"] = target, "outerHTML"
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
        result = test_key(key) if kind == "llm" else test_service_key(key)
        if not result.get("ok"):
            result = {**result, "fa_error": labels.key_error_fa(result.get("kind", ""))}
    else:
        raise Http404
    return render(request, "panel/_key_row.html", {"k": key, "kind": kind, "result": result})


# ------------------------------------------------------------------- profiles
def _profile_ctx(profile, **extra):
    steps = []
    ready, ready_steps, total_steps = setup.profile_ready(profile)
    per_step = setup.usable_keys(profile)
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
                "usable": per_step.get(s.model.slug, 0),
                "effort_warning": bool(
                    s.effort and s.model.effort_choices and s.effort not in s.model.effort_choices
                ),
                "no_effort_knob": bool(s.effort and not s.model.effort_template),
                "on_error": json.dumps(s.on_error, ensure_ascii=False) if s.on_error else "",
            }
        )
    fa_name, fa_desc = labels.profile_label(profile.slug)
    chain = [item["s"].model.display_name for item in steps]
    return {
        "p": profile,
        "fa_name": fa_name,
        "fa_desc": fa_desc,
        "chain": chain,
        "ready": ready,
        "ready_steps": ready_steps,
        "total_steps": total_steps,
        "steps": steps,
        "models": LLMModel.objects.filter(is_active=True),
        **extra,
    }


@staff
def profiles(request):
    ordered = sorted(Profile.objects.all(), key=lambda p: (labels.profile_order(p.slug), p.slug))
    ctxs = [_profile_ctx(p) for p in ordered]
    return render(
        request,
        "panel/profiles.html",
        {
            "page": "models",
            "profiles": ordered,
            "ctxs": ctxs,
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


# ----------------------------------------------------------------------- studio & runs
BUDGETS = {"": None, "300k": 300_000, "1m": 1_000_000, "3m": 3_000_000}


def _recent_runs(qs):
    rows = []
    for r in qs:
        u = summarize(run_id=r.pk)["total"]
        slides_count = len((r.output or {}).get("slides") or [])
        if not slides_count:
            slides_count = len(((r.output or {}).get("scenario") or {}).get("scenes") or [])
        rows.append(
            {
                "r": r,
                "slides": slides_count,
                "cost_usd": u["cost_usd"],
                "orphan": runner.is_orphan(r),
            }
        )
    return rows


def _studio_playbooks():
    """Active playbook skills that currently have at least one enabled binding and an approved version."""
    slugs = (
        SkillBinding.objects.filter(
            enabled=True, skill__is_enabled=True, skill__kind=Skill.Kind.PLAYBOOK
        )
        .values_list("skill_id", flat=True)
        .distinct()
    )
    out = []
    for sk in Skill.objects.filter(pk__in=slugs).prefetch_related("bindings"):
        v = sk.current()
        if not v:
            continue
        agents = [
            skill_runtime.ROLES[b.agent].label
            for b in sk.bindings.filter(enabled=True)
            if b.agent in skill_runtime.ROLES
        ]
        out.append({"sk": sk, "version": v, "agents": agents})
    return out


@staff
def studio(request):
    recent = Run.objects.filter(workflow="slides")[:8]
    checks = setup.setup_status()
    blockers = setup.blocking(checks)
    warns = setup.warnings(checks)
    return render(
        request,
        "panel/studio.html",
        {
            "page": "home",
            "recent": _recent_runs(recent),
            "playbooks": _studio_playbooks(),
            "canvas_presets": CANVAS_PRESETS,
            "checks": checks,
            "blockers": blockers,
            "warnings": warns,
            "setup_ready": not blockers and not warns,
        },
    )


def _uuid_or_none(v):
    try:
        return str(uuid.UUID(str(v)))
    except ValueError:
        return None


def _solo_ready() -> bool:
    profile = Profile.objects.filter(slug=solo.SOLO_PROFILE, is_active=True).first()
    return bool(profile) and setup.profile_ready(profile)[0]


@staff
@require_POST
def run_new(request):
    p = request.POST
    topic = p.get("topic", "").strip()
    ids = [u for u in (_uuid_or_none(x) for x in p.getlist("attach")) if u]
    by_id = {str(u.pk): u for u in Upload.objects.filter(pk__in=ids)}
    ups = [by_id[i] for i in ids if i in by_id]
    solo_mode = p.get("agent_mode") == "solo"
    err = None
    if not topic and not ups:
        err = "موضوع را بنویس یا فایلی پیوست کن"
    elif len(topic.encode("utf-8")) > 200_000:
        err = "متن بیشتر از ۲۰۰ کیلوبایت است؛ آن را به‌صورت فایل پیوست کن"
    elif solo_mode and not _solo_ready():
        err = "پروفایل «ایجنت Chat» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار"
    if err:
        resp = render(request, "panel/_new_form_error.html", {"error": err})
        resp["HX-Retarget"], resp["HX-Reswap"] = "#new-error", "innerHTML"
        return resp
    key = p.get("canvas", "auto")
    data: dict = {"topic": topic, "files": [], "refs": []}
    if p.get("agent_mode") in ("solo", "one_builder", "team"):
        data["agent_mode"] = p["agent_mode"]  # a form without the field keeps the old meaning: team
    if key in CANVAS_PRESETS:
        w, h = CANVAS_PRESETS[key]
        data.update(canvas={"width": w, "height": h}, canvas_mode="fixed")
    else:
        data["canvas_mode"] = "auto"
    for u in ups:
        item = {"upload": str(u.pk), "name": u.original_name}
        if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO, Upload.Kind.VIDEO):
            role = {"logo": "logo", "video": "video"}.get(u.kind, "photo")
            data["refs"].append({**item, "role": role})
        else:
            data["files"].append({**item, "kind": u.kind})
    snap = skill_runtime.snapshot(
        [s for s in p.getlist("skill") if s] if "skill_present" in p else None
    )
    run = Run.objects.create(
        workflow="slides",
        title=(topic or (ups[0].original_name if ups else "پروژه"))[:60],
        input=data,
        token_budget=BUDGETS.get(p.get("budget", "")),
        skills=snap,
    )
    runner.start(run.id)
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
@require_POST
def upload_create(request):
    f = request.FILES.get("file")
    if not f:
        return toast(HttpResponse(status=422), "فایلی انتخاب نشد", "error")
    try:
        up = uploads.store_upload(f)
    except uploads.UploadError as exc:
        return toast(HttpResponse(status=422), str(exc), "error")
    role = request.POST.get("role", "")
    field = request.POST.get("field") or "attach"
    return render(
        request,
        "panel/_upload_chip.html",
        {
            "u": up,
            "field": field,
            "role": role or ("logo" if up.kind == Upload.Kind.LOGO else "photo"),
        },
    )


@staff
def upload_file(request, pk):
    up = get_object_or_404(Upload, pk=pk)
    real = up.abspath()
    if not real.is_file():
        raise Http404
    resp = FileResponse(
        open(real, "rb"),
        content_type=up.mime or mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    return resp


@staff
def runs(request):
    qs = Run.objects.all()
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if q:
        qs = qs.filter(title__icontains=q)
    if status:
        qs = qs.filter(status=status)
    return render(
        request,
        "panel/runs.html",
        {
            "page": "runs",
            "runs": _recent_runs(qs[:50]),
            "q": q,
            "status_filter": status,
            "statuses": Run.Status.choices,
        },
    )


def _telemetry_ctx(run) -> dict:
    summary = summarize(run_id=run.pk)
    u = summary["total"]
    cached_pct = round(summary["cache_rate"] * 100)
    return {"usage": u, "cached_pct": cached_pct}


def scenario_from_form(original: dict, post) -> dict:
    sc = json.loads(json.dumps(original))
    keep = []
    for s in sc.get("scenes", []):
        if post.get(f"del-{s['id']}"):
            continue
        s["title"] = post.get(f"title-{s['id']}", s.get("title", ""))
        s["text"] = post.get(f"text-{s['id']}", s["text"])
        keep.append(s)
    sc["scenes"] = keep
    if post.get("canvas") in CANVAS_PRESETS:
        w, h = CANVAS_PRESETS[post["canvas"]]
        sc["canvas"] = {"width": w, "height": h}
    palette = (sc.get("design") or {}).get("palette") or {}
    for k in palette:
        if post.get(f"pal-{k}"):
            palette[k] = post[f"pal-{k}"]
    ids = {s["id"] for s in keep}
    sc["asset_needs"] = [n for n in sc.get("asset_needs", []) if n["scene_id"] in ids]
    return sc


@staff
def run_usage(request, pk):
    run = get_object_or_404(Run, pk=pk)
    return render(request, "panel/_usage.html", {"u": summarize(run_id=run.pk)})


# ------------------------------------------------------------- project workspace
def flow_version(run, orphan: bool) -> str:
    ev = RunEvent.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    ms = RunMessage.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    lc = LLMCall.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    sp = social_publish.version(run.pk)
    return f"{ev}.{ms}.{lc}.{run.status}.{int(run.busy)}.{int(orphan)}.{sp}"


def tree_version(run) -> str:
    renders = runner.workspace_root(run.id) / "renders"
    pngs = sum(1 for _ in renders.rglob("*.png")) if renders.exists() else 0
    a = Asset.objects.filter(run_id=run.pk).aggregate(n=Count("id"), m=Max("id"))
    rev = FileRevision.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    rnd = RunEvent.objects.filter(run_id=run.pk, type="render").aggregate(m=Max("id"))["m"] or 0
    sig = sync_articles.status_signature(run.pk)
    return f"{a['n']}.{a['m'] or 0}.{rev}.{rnd}.{pngs}.{len(uploads.run_upload_ids(run))}.{sig}"


def _approval_ctx(run) -> dict:
    if run.workflow == "slides":
        out = run.output or {}
        if (out.get("approval") or {}).get("status") != "pending" or not out.get("scenario"):
            return {}
        scenario = json.loads(
            json.dumps(out["scenario"])
        )  # a copy: the card adds a "need" key per scene
        needs = {n["scene_id"]: n for n in scenario.get("asset_needs", [])}
        for s in scenario.get("scenes", []):
            s["need"] = needs.get(s["id"])
        c = scenario.get("canvas") or {}
        canvas_key = next(
            (k for k, wh in CANVAS_PRESETS.items() if wh == (c.get("width"), c.get("height"))),
            "4:5",
        )
        return {
            "approval": True,
            "interrupt_kind": "approve_scenario",
            "interrupt_images": [],
            "scenario": scenario,
            "canvas_presets": CANVAS_PRESETS,
            "canvas_key": canvas_key,
            "interrupt_json": json.dumps(out["scenario"], ensure_ascii=False, indent=1),
        }
    if run.status != Run.Status.WAITING:
        return {}
    ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
    payload = ((ev.payload.get("payload") or [{}])[0]) if ev else {}
    shown = {k: v for k, v in payload.items() if k != "images"}
    return {
        "approval": True,
        "interrupt_kind": payload.get("kind", ""),
        "interrupt_images": payload.get("images", []),
        "scenario": None,
        "canvas_presets": CANVAS_PRESETS,
        "canvas_key": "4:5",
        "interrupt_json": json.dumps(shown, ensure_ascii=False, indent=1),
    }


def _flow_for(run):
    assets = list(Asset.objects.filter(run_id=run.pk))
    ups = {
        str(u.pk): u.original_name
        for u in Upload.objects.filter(pk__in=uploads.run_upload_ids(run))
    }
    names = {**{a.asset_id: (a.caption or a.asset_id) for a in assets}, **ups}
    return flow_mod.build_flow(run, assets={a.asset_id: a.path for a in assets}, names=names)


def _workspace_ctx(run, *, orphan: bool, v: str, tv: str, tree: bool = True) -> dict:
    approval_ctx = _approval_ctx(run)
    state = flow_mod.composer_state(run, orphan=orphan)
    ctx = {
        "run": run,
        "orphan": orphan,
        "flow": _flow_for(run),
        "state": state,
        "v": v,
        "tv": tv,
        "active": state == "running",
        "cancellable": (run.status in (Run.Status.QUEUED, Run.Status.RUNNING) or run.busy)
        and not orphan,
        "has_composer": run.workflow in ("slides", "resume", "landing")
        and run.status not in (Run.Status.FAILED, Run.Status.CANCELLED),
        "status_key": "interrupted" if orphan else run.status,
        **_telemetry_ctx(run),
        **approval_ctx,
        **social_publish.card_ctx(run),
    }
    if tree:
        ctx["tree"] = tree_mod.build_tree(run)
    return ctx


def _flow_response(request, run, *, force: bool = False):
    run.refresh_from_db()
    runner.heal_busy(run)
    orphan = runner.is_orphan(run)
    v, tv = flow_version(run, orphan), tree_version(run)
    q = request.GET
    if not force and q.get("v") == v and q.get("tv") == tv:
        return HttpResponse(status=204)  # چیزی عوض نشده: htmx هیچ swapی نمی‌کند
    ctx = _workspace_ctx(run, orphan=orphan, v=v, tv=tv, tree=force or q.get("tv") != tv)
    ctx["oob"] = True
    # کارت تایید فقط هنگام ورود/خروج از حالت waiting عوض می‌شود تا ویرایش کاربر پاک نشود
    ctx["with_approval"] = force or (q.get("ap") == "1") != bool(ctx.get("approval"))
    ctx["with_publish"] = force or (q.get("pp") or "") != ctx.get("publish_sig", "")
    return render(request, "panel/_flow_oob.html", ctx)


@staff
def run_detail(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    orphan = runner.is_orphan(run)
    ctx = _workspace_ctx(run, orphan=orphan, v=flow_version(run, orphan), tv=tree_version(run))
    return render(request, "panel/run_detail.html", {"page": "runs", **ctx})


@staff
def run_flow(request, pk):
    return _flow_response(request, get_object_or_404(Run, pk=pk))


@staff
def run_phase(request, pk, phase_id):
    run = get_object_or_404(Run, pk=pk)
    phase = next((p for p in _flow_for(run).phases if p.id == phase_id), None)
    if phase is None:
        raise Http404
    return render(request, "panel/_flow_lanes.html", {"run": run, "phase": phase, "active": False})


@staff
def run_action(request, pk, eid):
    run = get_object_or_404(Run, pk=pk)
    ev = get_object_or_404(RunEvent, pk=eid, run=run, type__in=["tool_call", "find"])
    return render(
        request, "panel/_flow_action_body.html", {"run": run, **flow_mod.action_detail(run, ev)}
    )


@staff
def run_preview(request, pk):
    run = get_object_or_404(Run, pk=pk)
    try:
        ctx = tree_mod.preview_ctx(run, request.GET.get("ref", ""))
    except tree_mod.PreviewError as exc:
        raise Http404(str(exc)) from exc
    return render(request, "panel/_preview.html", {"run": run, **ctx})


def _unique(name: str, seen: set[str]) -> str:
    p, n, cand = Path(name), 1, name
    while cand in seen:
        n += 1
        cand = f"{p.stem}-{n}{p.suffix}"
    seen.add(cand)
    return cand


@staff
def run_download(request, pk):
    """?what=slides (پیش‌فرض، با ?scenes=s1,s2 اختیاری) | media (ورودی‌های کاربر + تصاویر یافت‌شده)"""
    run = get_object_or_404(Run, pk=pk)
    root = runner.workspace_root(run.id)
    files: list[tuple[str, Path]] = []
    if request.GET.get("what") == "media":
        seen: set[str] = set()
        for uid in uploads.run_upload_ids(run):
            u = Upload.objects.filter(pk=uid).first()
            if u and u.abspath().is_file():
                files.append((f"inputs/{_unique(u.original_name, seen)}", u.abspath()))
        for a in Asset.objects.filter(run_id=run.pk).exclude(found_by__in=["user", "skill"]):
            if (root / a.path).is_file():
                files.append((f"found/{Path(a.path).name}", root / a.path))
        stem = "media"
    else:
        only = {s for s in request.GET.get("scenes", "").split(",") if s}
        renders_dir = root / "renders" / "main"
        files = (
            [(p.name, p) for p in sorted(renders_dir.glob("*.png")) if not only or p.stem in only]
            if renders_dir.exists()
            else []
        )
        if files and (root / "manifest.json").exists():
            files.append(("manifest.json", root / "manifest.json"))
        stem = "slides"
    if not files:
        raise Http404
    buf = tempfile.SpooledTemporaryFile(max_size=50 * 1024 * 1024)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for arc, path in files:
            z.write(path, arcname=arc)
    buf.seek(0)
    return FileResponse(
        buf,
        as_attachment=True,
        filename=f"{stem}-{str(pk)[:8]}.zip",
        content_type="application/zip",
    )


def _answer_approval(request, run):
    """The user answered the approval card of a slides project: a state change plus ONE message to the Orchestrator."""
    out = run.output or {}
    if (out.get("approval") or {}).get("status") != "pending" or run.busy:
        return toast(HttpResponse(status=409), "سناریویی منتظر تایید نیست", "warning")
    post, original = request.POST, out.get("scenario") or {}
    if post.get("decision") == "approve":
        raw = post.get("scenario", "").strip()
        try:
            edited = json.loads(raw) if raw else scenario_from_form(original, post)
            new = ScenarioPackage.model_validate(edited).model_dump()
        except (json.JSONDecodeError, ValueError) as exc:
            resp = toast(HttpResponse(status=409), f"سناریو نامعتبر است: {str(exc)[:200]}", "error")
            resp["HX-Reswap"] = "none"
            return resp
        text = orchestrate.approval_message(original, new)
        orchestrate.apply_plan(run.pk, new)  # also rewrites canvas.json and slide-kit/design.*
        orchestrate.set_approval(run.pk, "approved")
    else:
        feedback = post.get("feedback", "").strip() or "کوتاه‌تر و دقیق‌تر بازنویسی کن"
        text = orchestrate.rejection_message(feedback)
        orchestrate.set_approval(run.pk, "rejected", feedback)
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=run.pk).update(busy=True)  # before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_resume(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.workflow == "slides":
        return _answer_approval(request, run)
    if (
        run.status != Run.Status.WAITING
    ):  # other workflows (approve_skill) still pause on a LangGraph interrupt
        return toast(HttpResponse(status=409), "این اجرا منتظر تایید نیست", "warning")
    if request.POST.get("decision") == "approve":
        value: dict = {"approved": True}
    else:
        value = {
            "approved": False,
            "feedback": request.POST.get("feedback", "").strip() or "کوتاه‌تر و دقیق‌تر بازنویسی کن",
        }
    Run.objects.filter(pk=run.pk, status=Run.Status.WAITING).update(status=Run.Status.RUNNING)
    runner.start(run.id, resume=value)
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_cancel(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.busy or run.status in (Run.Status.QUEUED, Run.Status.RUNNING, Run.Status.WAITING):
        Run.objects.filter(pk=pk).update(
            status=Run.Status.CANCELLED
        )  # guarded() stops before the next model call
    return HttpResponse(status=204)


@staff
@require_POST
def run_continue(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    if run.workflow == "leads":
        if not runner.is_orphan(run):
            return toast(HttpResponse(status=409), "این اجرا نیاز به ادامه ندارد", "warning")
        leads_service.enqueue(run.id)
        return _flow_response(request, run, force=True)
    if run.workflow == "slides" and run.status in (Run.Status.FAILED, Run.Status.CANCELLED):
        key = solo.SOLO_THREAD if run.is_solo else orchestrate.THREAD
        if not threads.exists(run.pk, key):
            return toast(
                HttpResponse(status=409), "چیزی برای ادامه نیست؛ پروژه‌ی جدید بساز", "warning"
            )
        Run.objects.filter(pk=run.pk).update(status=Run.Status.DONE, error="")
        msg = RunMessage.objects.create(run=run, role="user", content="ادامه بده")
        Run.objects.filter(pk=run.pk).update(busy=True)
        runner.start_chat(run.id, "ادامه بده", user_message_id=msg.pk)
        return _flow_response(request, run, force=True)
    if not runner.is_orphan(run):
        return toast(HttpResponse(status=409), "این اجرا نیاز به ادامه ندارد", "warning")
    runner.start(
        run.id, continue_=True
    )  # the node resumes from the LangGraph checkpoint and finds its thread
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_fail_orphan(request, pk):
    from django.utils import timezone

    run = get_object_or_404(Run, pk=pk)
    if not runner.is_orphan(run):
        return toast(HttpResponse(status=409), "این اجرا در حال اجرا نیست", "warning")
    Run.objects.filter(pk=run.pk).update(
        status=Run.Status.FAILED,
        finished_at=timezone.now(),
        error="اجرا با ری‌استارت سرور قطع شد و توسط کاربر پایان داده شد.",
    )
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_chat(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    text = request.POST.get("message", "").strip()
    ids = [u for u in (_uuid_or_none(x) for x in request.POST.getlist("upload")) if u]
    if not text and not ids:
        return HttpResponse(status=204)
    if run.busy or run.status != Run.Status.DONE:
        return toast(HttpResponse(status=409), "اجرا هنوز مشغول است", "warning")
    order = {i: n for n, i in enumerate(ids)}
    ups = sorted(Upload.objects.filter(pk__in=ids), key=lambda u: order[str(u.pk)])
    if not request.POST.get("confirm_stale"):
        agent = (
            "resume"
            if run.workflow == "resume"
            else "landing"
            if run.workflow == "landing"
            else (solo.SOLO_AGENT if run.is_solo else orchestrate.AGENT)
        )
        st = chat.cache_state(run.pk, agent=agent)
        if st and st["stale"]:
            resp = render(
                request,
                "panel/_stale_modal.html",
                {
                    "st": st,
                    "post_url": request.path,
                    "target": "#composer-slot",
                    "swap": "none",
                    "fields": {"message": text, "upload": ids, "confirm_stale": "1"},
                },
            )
            resp["HX-Retarget"], resp["HX-Reswap"] = "#modal-slot", "innerHTML"
            return resp
    root, attachments = runner.workspace_root(run.id), []
    try:
        for u in ups:
            if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO, Upload.Kind.VIDEO):
                attachments.append(
                    workflow_assets.register_upload(
                        run.id, root, u, caption=u.original_name
                    ).asset_id
                )
            elif u.kind == Upload.Kind.DOCUMENT:
                d = tools_inputs.inputs_dir(run.id)
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{u.pk}.txt").write_text(documents.extract_text(u), encoding="utf-8")
                attachments.append(str(u.pk))
            else:  # audio: خود Orchestrator با ابزار transcribe_audio می‌خواند
                attachments.append(str(u.pk))
    except (documents.DocumentError, AssetError) as exc:
        return toast(HttpResponse(status=422), str(exc), "error")
    if note := social_publish.take_report(run.pk, wait_for_all=False):
        threads.note(run.pk, solo.SOLO_THREAD if run.is_solo else orchestrate.THREAD, note)
    msg = RunMessage.objects.create(run=run, role="user", content=text, attachments=attachments)
    Run.objects.filter(pk=pk).update(busy=True)  # قبل از شروع ترد: ارسال دوباره‌ی همزمان ممکن نیست
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return _flow_response(request, run, force=True)


# ---------------------------------------------------------------------- skills
def _skill_ctx(sk: Skill, **extra):
    versions = list(sk.versions.all())
    cur = sk.current()
    latest = cur or (versions[0] if versions else None)
    manifest = latest.manifest if latest else {}
    return {
        "sk": sk,
        "versions": versions,
        "templates": manifest.get("templates", []) if sk.kind == Skill.Kind.TEMPLATE else [],
        "latest_manifest": manifest,
        "approx_tokens": manifest.get("approx_tokens", 0),
        "file_count": len(manifest.get("files", [])),
        **extra,
    }


def _matrix_ctx():
    roles = [{"key": k, "label": r.label, "tools": r.tools} for k, r in skill_runtime.ROLES.items()]
    playbooks = list(Skill.objects.filter(kind=Skill.Kind.PLAYBOOK).order_by("slug"))
    bindings = {(b.skill_id, b.agent): b for b in SkillBinding.objects.filter(skill__in=playbooks)}
    rows = []
    for sk in playbooks:
        cur = sk.current()
        latest = cur or sk.versions.order_by("-number").first()
        approx = latest.manifest.get("approx_tokens", 0) if latest else 0
        cells = []
        for role in roles:
            b = bindings.get((sk.pk, role["key"]))
            delivery = b.delivery if b else ("index" if role["tools"] else "inline")
            if not role["tools"]:
                delivery = "inline"
            enabled = bool(b and b.enabled)
            cells.append(
                {
                    "skill": sk,
                    "role": role,
                    "binding": b,
                    "enabled": enabled,
                    "delivery": delivery,
                    "approx_tokens": approx if delivery == "inline" else 0,
                    "warn_large": bool(enabled and delivery == "inline" and approx > 4000),
                }
            )
        rows.append({"sk": sk, "has_approved": bool(cur), "approx": approx, "cells": cells})
    return {"roles": roles, "rows": rows}


@staff
def skills_page(request):
    tab = request.GET.get("tab", "library")
    if tab not in ("library", "matrix", "upload"):
        tab = "library"
    return render(
        request,
        "panel/skills.html",
        {
            "page": "skills",
            "tab": tab,
            "items": [_skill_ctx(s) for s in Skill.objects.all()],
            **_matrix_ctx(),
        },
    )


@staff
@require_POST
def skill_upload(request):
    f = request.FILES.get("file")
    if not f:
        return toast(HttpResponse(status=422), "فایلی انتخاب نشد", "error")
    try:
        version, _manifest = skills.ingest_playbook(f.name, f.read())
    except skills.SkillError as exc:
        return toast(HttpResponse(status=422), str(exc), "error")
    resp = render(request, "panel/_skill.html", _skill_ctx(version.skill, error=""))
    return toast(
        resp,
        f"پیش‌نویس v{version.number} برای «{version.skill.name}» ساخته شد",
        "success",
    )


@staff
def skill_matrix(request):
    return render(request, "panel/_skill_matrix.html", _matrix_ctx())


@staff
@require_POST
def skill_bind(request, slug):
    sk = get_object_or_404(Skill, slug=slug, kind=Skill.Kind.PLAYBOOK)
    agent = request.POST.get("agent", "").strip()
    if agent not in skill_runtime.ROLES:
        raise Http404
    role = skill_runtime.ROLES[agent]
    enabled = request.POST.get("enabled") in ("1", "true", "on", "yes")
    delivery = request.POST.get("delivery", "index" if role.tools else "inline")
    if not role.tools or delivery not in ("index", "inline"):
        delivery = "inline" if not role.tools else "index"
    b, _ = SkillBinding.objects.update_or_create(
        skill=sk,
        agent=agent,
        defaults={"enabled": enabled, "delivery": delivery},
    )
    latest = sk.current() or sk.versions.order_by("-number").first()
    approx = latest.manifest.get("approx_tokens", 0) if latest else 0
    cell = {
        "skill": sk,
        "role": {"key": agent, "label": role.label, "tools": role.tools},
        "binding": b,
        "enabled": b.enabled,
        "delivery": b.delivery,
        "approx_tokens": approx if b.delivery == "inline" else 0,
        "warn_large": bool(b.enabled and b.delivery == "inline" and approx > 4000),
    }
    return render(request, "panel/_skill_cell.html", {"c": cell})


@staff
@require_POST
def skill_version_action(request, slug, number, action):
    version = get_object_or_404(SkillVersion, skill__slug=slug, number=number)
    error = ""
    if action == "delete":
        if version.status == SkillVersion.Status.APPROVED:
            error = "نسخه‌ی تاییدشده قابل حذف نیست"
        else:
            import shutil

            sk = version.skill
            d = skills.version_dir(sk.slug, version.number)
            version.delete()
            shutil.rmtree(d, ignore_errors=True)
            if not sk.versions.exists():
                sk.delete()
                return HttpResponse("")
            return render(request, "panel/_skill.html", _skill_ctx(sk, error=""))
    else:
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
    if skill.kind != Skill.Kind.TEMPLATE:
        return render(
            request,
            "panel/_skill.html",
            _skill_ctx(skill, error="افزودن لوگو فقط برای اسکیل‌های قالبی است"),
        )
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
    if request.GET.get("modal") == "1" and real.suffix.lower() in skills.TEXT_EXT:
        text = real.read_text(encoding="utf-8")
        return render(
            request,
            "panel/_skill_file_modal.html",
            {
                "slug": slug,
                "number": number,
                "path": path,
                "text": text,
                "is_md": real.suffix.lower() == ".md",
            },
        )
    resp = FileResponse(
        open(real, "rb"),
        content_type=mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; sandbox"  # an SVG opened directly runs nothing
    )
    return resp


# ---------------------------------------------------------------------- network & CDN
def _network_ctx(error: str = "") -> dict:
    mode, hosts = render_config.get_policy()
    st = RenderSettings.objects.filter(pk=1).first()
    current_mode = st.mode if st else mode
    cdns = list(RenderCDN.objects.all())
    return {
        "page": "network",
        "mode": current_mode,
        "modes": RenderSettings.MODES,
        "cdns": cdns,
        "using_defaults": not cdns,
        "default_hosts": hosts if not cdns else (),
        "error": error,
    }


@staff
def network(request):
    return render(request, "panel/network.html", _network_ctx())


@staff
@require_POST
def network_action(request, action):
    p, error = request.POST, ""
    if action == "mode" and p.get("mode") in dict(RenderSettings.MODES):
        RenderSettings.objects.update_or_create(pk=1, defaults={"mode": p["mode"]})
    elif action == "add":
        try:
            RenderCDN.objects.get_or_create(
                host=render_config.clean_host(p.get("host", "")),
                defaults={"note": p.get("note", "")[:200]},
            )
        except ValueError as exc:
            error = str(exc)
    elif action == "toggle":
        c = get_object_or_404(RenderCDN, pk=p.get("id"))
        c.is_active = not c.is_active
        c.save(update_fields=["is_active"])
    elif action == "delete":
        get_object_or_404(RenderCDN, pk=p.get("id")).delete()
    elif action == "clear_cache":
        shutil.rmtree(settings.RENDER_CACHE_DIR, ignore_errors=True)
    else:
        raise Http404
    return render(request, "panel/_network.html", _network_ctx(error=error))
