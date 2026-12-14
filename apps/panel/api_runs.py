import mimetypes
import re

from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from apps.llm.models import LLMCall
from apps.workflows import runner
from apps.workflows.models import Asset, FileRevision, Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError


class RunSerializer(serializers.ModelSerializer):
    class Meta:
        model = Run
        fields = [
            "id",
            "workflow",
            "title",
            "status",
            "input",
            "output",
            "error",
            "token_budget",
            "created_at",
            "finished_at",
        ]
        read_only_fields = ["status", "output", "error", "created_at", "finished_at"]


class RunViewSet(viewsets.ModelViewSet):
    queryset = Run.objects.all()
    serializer_class = RunSerializer
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        run = serializer.save()
        runner.start(run.id)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        """Poll with ?after=<last event id>. LLM details are merged in by llm_call_id."""
        after = int(request.query_params.get("after", 0))
        evs = list(RunEvent.objects.filter(run_id=pk, id__gt=after)[:500])
        calls = {
            c.pk: c
            for c in LLMCall.objects.filter(
                pk__in=[e.llm_call_id for e in evs if e.llm_call_id]
            ).select_related("model", "key")
        }
        out = []
        for e in evs:
            row = {
                "id": e.id,
                "type": e.type,
                "agent": e.agent,
                "node": e.node,
                "payload": e.payload,
                "at": e.created_at,
            }
            c = calls.get(e.llm_call_id)
            if c:
                row["llm"] = {
                    "id": c.pk,
                    "model": c.model.display_name if c.model else "",
                    "key": c.key.label if c.key else "",
                    "attempt": c.attempt,
                    "in": c.input_tokens,
                    "out": c.output_tokens,
                    "reasoning": c.reasoning_tokens,
                    "cached": c.cached_tokens,
                    "latency_ms": c.latency_ms,
                    "cost_usd": float(c.cost_usd or 0),
                }
            out.append(row)
        run = Run.objects.get(pk=pk)
        return Response({"status": run.status, "events": out})

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        run = self.get_object()
        if run.status != Run.Status.WAITING:
            return Response({"error": f"run is {run.status}, not waiting_input"}, status=409)
        runner.start(run.id, resume=request.data.get("value", {}))
        return Response({"ok": True})

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        Run.objects.filter(pk=pk).exclude(status__in=["done", "failed"]).update(status="cancelled")
        return Response({"ok": True})

    @action(detail=True, methods=["get"])
    def files(self, request, pk=None):
        latest = {}
        for r in FileRevision.objects.filter(run_id=pk):
            latest[r.path] = r
        return Response(
            [
                {
                    "path": p,
                    "revisions": FileRevision.objects.filter(run_id=pk, path=p).count(),
                    "agent": r.agent,
                    "content": r.content,
                }
                for p, r in latest.items()
            ]
        )

    @action(detail=True, methods=["get"])
    def assets(self, request, pk=None):
        return Response(
            [
                {**a.brief(), "url": f"/panel/media/{pk}/{a.path}"}
                for a in Asset.objects.filter(run_id=pk)
            ]
        )


def _slice(f, length: int, chunk: int = 64 * 1024):
    try:
        while length > 0:
            data = f.read(min(chunk, length))
            if not data:
                break
            length -= len(data)
            yield data
    finally:
        f.close()


def _serve(request, real):
    """The file, with HTTP Range support (videos must seek)."""
    ctype = mimetypes.guess_type(real.name)[0] or "application/octet-stream"
    size = real.stat().st_size
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", "").strip())
    if not m or not (m[1] or m[2]):
        resp = FileResponse(open(real, "rb"), content_type=ctype)
        resp["Accept-Ranges"] = "bytes"
        return resp
    if m[1]:
        start, end = int(m[1]), min(int(m[2] or size - 1), size - 1)
    else:  # "bytes=-N": the last N bytes
        start, end = max(0, size - int(m[2])), size - 1
    if start > end:
        resp = HttpResponse(status=416)
        resp["Content-Range"] = f"bytes */{size}"
        return resp
    f = open(real, "rb")
    f.seek(start)
    resp = StreamingHttpResponse(_slice(f, end - start + 1), status=206, content_type=ctype)
    resp["Content-Range"] = f"bytes {start}-{end}/{size}"
    resp["Content-Length"] = str(end - start + 1)
    resp["Accept-Ranges"] = "bytes"
    return resp


@api_view(["GET"])
def media(request, run_id, path):
    """Serve images/renders/files of one run. Same path rules as the agents' Workspace."""
    ws = Workspace(runner.workspace_root(run_id), SCOPES["orchestrator"])
    try:
        real, _ = ws.resolve(path)
    except WorkspaceError as exc:
        raise Http404(str(exc)) from exc
    if not real.is_file():
        raise Http404
    return _serve(request, real)
