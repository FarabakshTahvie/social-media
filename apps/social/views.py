"""The only public route of the project: a slide picture for a network that downloads it (Instagram)."""

import hashlib

from django.core import signing
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET

from apps.social import instagram, media, publish
from apps.workflows import runner
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError


@require_GET
def slide_jpeg(request, token):
    try:
        d = signing.loads(token, salt=media.SALT, max_age=media.TTL_S)
        scene = d["s"]
    except (signing.BadSignature, KeyError, TypeError):
        raise Http404 from None
    if not publish.SCENE_RE.fullmatch(scene):
        raise Http404
    ws = Workspace(runner.workspace_root(d["r"]), SCOPES["orchestrator"])
    try:
        real, _ = ws.resolve(f"renders/{publish.DECK}/{scene}.png")
    except WorkspaceError:
        raise Http404 from None
    if not real.is_file():
        raise Http404
    raw = real.read_bytes()
    if hashlib.sha256(raw).hexdigest()[:16] != d["h"]:  # the slide changed after the preview
        raise Http404
    resp = HttpResponse(instagram.jpeg_from_png(raw), content_type="image/jpeg")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
