"""HTML slide -> PNG. Chromium lives on ONE dedicated thread (never touches the ORM)."""

import hashlib
import queue
import threading
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from playwright.sync_api import sync_playwright

from apps.workflows.render_policy import RequestCache, decide

CHECK_JS = """
() => {
  const W = window.innerWidth, H = window.innerHeight, issues = [];
  const bad = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (r.right > W + 1 || r.bottom > H + 1 || r.left < -1 || r.top < -1)
      bad.push(el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).split(' ')[0] : ''));
  });
  if (bad.length) issues.push('outside canvas: ' + [...new Set(bad)].slice(0, 6).join(', '));
  const clipped = [...document.querySelectorAll('body *')].filter(
    el => el.scrollHeight > el.clientHeight + 2 && getComputedStyle(el).overflow !== 'visible'
          && el.clientHeight > 0).map(el => el.tagName.toLowerCase());
  if (clipped.length) issues.push('text/content clipped in: ' + [...new Set(clipped)].slice(0, 6).join(', '));
  const broken = [...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'));
  if (broken.length) issues.push('broken images: ' + broken.join(', '));
  const failedFonts = [...document.fonts].filter(f => f.status === 'error').map(f => f.family);
  if (failedFonts.length) issues.push('fonts failed to load: ' + [...new Set(failedFonts)].join(', '));
  return issues;
}
"""


@dataclass
class RenderReport:
    path: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    issues: list[str] = field(default_factory=list)
    blocked_requests: list[str] = field(default_factory=list)


class BrowserWorker:
    """Runs callables fn(browser) one at a time on a dedicated daemon thread."""

    def __init__(self, launch=None):
        self._launch = launch or self._default_launch
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._guard = threading.Lock()

    @staticmethod
    def _default_launch():
        pw = sync_playwright().start()
        return pw, pw.chromium.launch()

    def _ensure(self):
        with self._guard:
            if not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(
                    target=self._loop, name="render-worker", daemon=True
                )
                self._thread.start()

    def _loop(self):
        pw = browser = None
        while True:
            fn, fut = self._q.get()
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                if browser is None or not browser.is_connected():
                    if pw is not None:
                        try:
                            pw.stop()
                        except Exception:  # noqa: BLE001
                            pass
                    pw, browser = self._launch()
                fut.set_result(fn(browser))
            except BaseException as exc:  # noqa: BLE001  (the worker must survive any job)
                fut.set_exception(exc)

    def run(self, fn, timeout: float = 180):
        self._ensure()
        fut: Future = Future()
        self._q.put((fn, fut))
        return fut.result(timeout=timeout)


_worker = BrowserWorker()


def run_on_browser(fn, timeout: float = 240):
    """Run fn(browser) on the render-worker thread: the only thread that may touch Chromium."""
    return _worker.run(fn, timeout=timeout)


def render_html(
    workspace_root: Path,
    html_rel: str,
    out_rel: str,
    *,
    width: int,
    height: int,
    scale: float = 1.0,
    mode: str | None = None,
    allowed_hosts=None,
    cache: RequestCache | None = None,
) -> RenderReport:
    from apps.workflows.render_config import get_policy  # ORM only here on the caller thread

    root = Path(workspace_root).resolve()
    html_path = (root / html_rel).resolve()
    if mode is None or allowed_hosts is None:
        p_mode, p_hosts = get_policy()
        mode = mode or p_mode
        allowed_hosts = allowed_hosts if allowed_hosts is not None else p_hosts
    cache = cache or RequestCache(settings.RENDER_CACHE_DIR)
    blocked: list[str] = []

    def job(browser):
        def guard(route):
            req = route.request
            d = decide(
                req.url, req.resource_type, root=root, mode=mode, allowed_hosts=allowed_hosts
            )
            if not d.allow:
                blocked.append(f"{req.url[:150]} ({d.reason})")
                return route.abort()
            if not d.remote:
                return route.continue_()
            hit = cache.get(req.url)
            if hit:
                return route.fulfill(
                    status=hit["status"],
                    body=hit["body"],
                    headers={
                        "content-type": hit["content_type"],
                        "access-control-allow-origin": "*",
                    },
                )
            try:
                resp = route.fetch(timeout=15_000)
                final = decide(
                    resp.url, req.resource_type, root=root, mode=mode, allowed_hosts=allowed_hosts
                )
                if not final.allow:  # a redirect must not escape the policy
                    blocked.append(f"{resp.url[:150]} (redirect: {final.reason})")
                    return route.abort()
                body = resp.body()
            except Exception as exc:  # noqa: BLE001
                blocked.append(f"{req.url[:150]} (fetch failed: {str(exc)[:80]})")
                return route.abort()
            cache.put(req.url, resp.status, resp.headers.get("content-type", ""), body)
            return route.fulfill(
                response=resp,
                body=body,
                headers={**resp.headers, "access-control-allow-origin": "*"},
            )

        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=scale,
            java_script_enabled=True,
        )
        try:
            ctx.route("**/*", guard)
            page = ctx.new_page()
            page.goto(html_path.as_uri(), wait_until="load")
            try:  # CDN fonts/scripts can arrive after 'load'
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:  # noqa: BLE001  (a slow CDN must not kill the render)
                pass
            page.evaluate("document.fonts.ready")
            issues = page.evaluate(CHECK_JS)
            out = root / out_rel
            out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(out), type="png", clip={"x": 0, "y": 0, "width": width, "height": height}
            )
        finally:
            ctx.close()
        data = out.read_bytes()
        return RenderReport(
            out_rel,
            int(width * scale),
            int(height * scale),
            len(data),
            hashlib.sha256(data).hexdigest(),
            issues,
            blocked,
        )

    return _worker.run(job)
