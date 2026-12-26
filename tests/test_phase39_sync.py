"""Tests for Phase 39 AI-2..AI-6: sync client, tasks, resume bundle/push, article HTML/push, landing kit/agent/service."""

import io
import json
from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from apps.landing import agent as landing_agent
from apps.landing import kit as landing_kit
from apps.landing import service as landing_service
from apps.landing.models import LandingVersion
from apps.resume import kit as resume_kit
from apps.resume import service as resume_service
from apps.resume.models import ResumeVersion
from apps.sync import articles as sync_articles
from apps.sync import landing_push, resume_push
from apps.sync.client import FarabakhshClient, SyncError
from apps.sync.media import media_item_for, webp_variants
from apps.sync.models import SyncRecord
from apps.sync.tasks import enqueue, run_record, tick
from apps.workflows.models import Run


def _make_image_bytes(w=1600, h=900, fmt="JPEG", color=(40, 80, 120)) -> bytes:
    buf = io.BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    im = Image.new(mode, (w, h), (*color, 180) if mode == "RGBA" else color)
    im.save(buf, fmt)
    return buf.getvalue()


@pytest.mark.django_db
class TestSyncClientAndTasks:
    def test_client_error_mapping_and_scrub(self):
        secret = "super-secret-token-xyz"

        def make_client(handler):
            return FarabakhshClient(
                "https://fb.example", secret, transport=httpx.MockTransport(handler)
            )

        with make_client(lambda r: httpx.Response(401, json={"error": f"bad {secret}"})) as cli:
            with pytest.raises(SyncError) as ei:
                cli.ping()
            assert ei.value.kind == "auth"
            assert ei.value.is_fatal
            assert secret not in str(ei.value)

        with make_client(lambda r: httpx.Response(404, text="not found")) as cli:
            with pytest.raises(SyncError) as ei:
                cli.ping()
            assert ei.value.kind == "disabled"
            assert ei.value.is_fatal

        with make_client(
            lambda r: httpx.Response(409, json={"code": "missing_media", "missing": ["abc"]})
        ) as cli:
            with pytest.raises(SyncError) as ei:
                cli.post_json("resume/", {})
            assert ei.value.kind == "missing_media"
            assert not ei.value.is_fatal
            assert ei.value.payload["missing"] == ["abc"]

        with make_client(lambda r: httpx.Response(400, json={"error": "bad"})) as cli:
            with pytest.raises(SyncError) as ei:
                cli.post_json("resume/", {})
            assert ei.value.kind == "validation"
            assert ei.value.is_fatal

        with make_client(lambda r: httpx.Response(502, text="bad gateway")) as cli:
            with pytest.raises(SyncError) as ei:
                cli.ping()
            assert ei.value.kind == "server"
            assert not ei.value.is_fatal

        with make_client(
            lambda r: httpx.Response(200, json={"ok": True, "schema_version": 2})
        ) as cli:
            with pytest.raises(SyncError) as ei:
                cli.ping()
            assert ei.value.kind == "validation"

    def test_client_put_media_sets_content_length_and_streams(self, tmp_path):
        p = tmp_path / "pic.webp"
        p.write_bytes(b"RIFF1234WEBPdata")
        item = media_item_for(p, "webp")
        seen = {}

        def handler(request: httpx.Request):
            seen["method"] = request.method
            seen["url"] = str(request.url)
            seen["cl"] = request.headers.get("content-length")
            seen["ct"] = request.headers.get("content-type")
            seen["body"] = request.read()
            return httpx.Response(
                200, json={"ok": True, "url": f"/pub/{item.sha256}.webp", "size": item.size}
            )

        with FarabakhshClient(
            "https://fb.example", "tok", transport=httpx.MockTransport(handler)
        ) as cli:
            res = cli.put_media(item)
        assert res["ok"] is True
        assert seen["method"] == "PUT"
        assert seen["cl"] == str(item.size)
        assert seen["ct"] == "image/webp"
        assert seen["body"] == b"RIFF1234WEBPdata"

    def test_webp_variants_and_alpha(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        src_png = tmp_path / "logo.png"
        src_png.write_bytes(_make_image_bytes(1000, 500, "PNG"))
        vs = webp_variants(src_png, widths=(640, 1280, 1920))
        # Must not upscale beyond 1000
        assert [v["w"] for v in vs] == [640, 1000]
        assert vs[0]["ext"] == "webp"
        with Image.open(vs[0]["item"].path) as im:
            assert im.mode == "RGBA"

    @override_settings(FARABAKHSH_BASE_URL="https://fb.example", FARABAKHSH_SYNC_TOKEN="tok")
    def test_task_backoff_fatal_and_tick(self):
        rec = enqueue(SyncRecord.Kind.RESUME, "resume", "a" * 64, dispatch=False)
        with patch("apps.sync.tasks._dispatch", side_effect=SyncError("network", "down")):
            assert run_record(rec.pk) == "failed"
        rec.refresh_from_db()
        assert rec.status == SyncRecord.Status.FAILED
        assert rec.attempts == 1
        assert not rec.fatal
        assert rec.next_attempt_at is not None

        # Second claim on same running record is skipped
        SyncRecord.objects.filter(pk=rec.pk).update(status=SyncRecord.Status.RUNNING)
        assert run_record(rec.pk) == "skipped"

        # Stale running record is reset by tick()
        SyncRecord.objects.filter(pk=rec.pk).update(
            started_at=timezone.now() - timedelta(minutes=35)
        )
        with patch("apps.sync.tasks.run.delay") as mock_delay:
            n = tick()
        assert n == 1
        mock_delay.assert_called_once_with(rec.pk)

        # Fatal error sets fatal=True and stops auto retry
        with patch("apps.sync.tasks._dispatch", side_effect=SyncError("auth", "401")):
            assert run_record(rec.pk) == "fatal"
        rec.refresh_from_db()
        assert rec.fatal is True
        assert rec.next_attempt_at is None


@pytest.mark.django_db
class TestResumeSync:
    def test_print_copy_downscales_large_image(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        src = tmp_path / "big.jpg"
        src.write_bytes(_make_image_bytes(2800, 1400, "JPEG"))
        out = resume_kit.print_copy(src)
        assert out != src
        with Image.open(out) as im:
            assert max(im.size) <= resume_kit.PRINT_MAX_SIDE

    def test_public_bundle_and_push_with_409_retry(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        im = resume_service.add_image(_make_image_bytes(800, 600, "JPEG"), caption="test")
        body = f"""---
title: "رزومه"
subtitle: "زیرعنوان"
cover_image: {im.asset_id}
---

## معرفی
متن آزمایشی.
"""
        v = resume_service.create_draft(body, source=ResumeVersion.Source.USER)
        resume_service.publish(v.number)

        fake_pdf = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 280]>>endobj\nxref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \ntrailer<</Size 4/Root 1 0 R>>\nstartxref\n182\n%%EOF"
        with patch.object(resume_kit, "render_pdf", return_value=fake_pdf):
            b = resume_service.public_bundle(v, resume_kit.DEFAULT_THEME)
            assert b["pdf"]["size"] == len(fake_pdf)
            assert len(b["pages"]) == 1
            assert b["thumb"]["path"].suffix == ".webp"

            uploads = []
            commit_calls = []

            def handler(request: httpx.Request):
                if request.url.path.endswith("/media/missing/"):
                    data = json.loads(request.content)
                    return httpx.Response(200, json={"missing": [data["items"][0]["sha256"]]})
                if request.method == "PUT":
                    sha = request.url.path.split("/")[-1].split(".")[0]
                    uploads.append(sha)
                    return httpx.Response(200, json={"ok": True, "url": f"/pub/{sha}", "size": 10})
                if request.url.path.endswith("/resume/"):
                    commit_calls.append(1)
                    if len(commit_calls) == 1:
                        return httpx.Response(
                            409, json={"code": "missing_media", "missing": [b["thumb"]["sha256"]]}
                        )
                    return httpx.Response(
                        200, json={"ok": True, "url": "https://fb.example/resume"}
                    )
                return httpx.Response(404)

            cli = FarabakhshClient(
                "https://fb.example", "tok", transport=httpx.MockTransport(handler)
            )
            with cli:
                res = resume_push.push_resume(client=cli)
            assert res["ok"] is True
            assert len(commit_calls) == 2
            assert b["thumb"]["sha256"] in uploads


@pytest.mark.django_db
class TestArticleSync:
    def test_sanitize_and_media_rewrite(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        run = Run.objects.create(workflow="slides", title="art")
        root = tmp_path / "jobs" / str(run.pk)
        (root / "article").mkdir(parents=True)
        (root / "assets").mkdir(parents=True)
        (root / "assets" / "pic.jpg").write_bytes(_make_image_bytes(1000, 600, "JPEG"))
        md_text = """# عنوان مقاله

متن امن <script>alert(1)</script> و <iframe src="https://evil.test"></iframe> و <a href="javascript:alert(1)">لینک بد</a> و <img src="x" onerror="alert(1)">.

![توضیح عکس](../assets/pic.jpg)
"""
        (root / "article" / "post.md").write_text(md_text, encoding="utf-8")
        with patch("apps.workflows.runner.workspace_root", return_value=root):
            st = sync_articles.state(run, "article/post.md")
        assert st["title"] == "عنوان مقاله"
        assert "<script" not in st["body_html"]
        assert "<iframe" not in st["body_html"]
        assert "javascript:" not in st["body_html"]
        assert "onerror" not in st["body_html"]
        assert 'src="media/' in st["body_html"]
        assert st["cover"] is not None
        # Unsendable/stripped inline elements (<iframe src>, <img src="x"> without alt/file, javascript: link) are now reported in problems
        assert st["problems"]
        assert any("x" in p for p in st["problems"])


@pytest.mark.django_db
class TestLandingApp:
    def test_starter_is_lint_clean_and_guide_consistent(self):
        starter = landing_service.starter()
        assert landing_kit.lint(starter, set()) == []
        doc = landing_kit.parse(starter)
        assert doc.blocks[0].type == "hero"
        for name in landing_kit.NAMES:
            assert f"`{name}`" in landing_agent.GUIDE
        for action in landing_kit.ACTIONS:
            assert f"`{action}`" in landing_agent.GUIDE
        for icon in landing_kit.ICONS:
            assert f"`{icon}`" in landing_agent.GUIDE

    def test_lint_rules_and_shared_image_usage(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        im = resume_service.add_image(_make_image_bytes(1200, 675, "JPEG"), caption="hero")
        bad = (
            landing_service.starter()
            .replace("cta:phone", "cta:unknown")
            .replace("::: slot contact", "::: slot x")
        )
        issues = landing_kit.lint(bad, {im.asset_id})
        assert issues

        good = landing_service.starter().replace(
            "::: hero", f'::: hero image={im.asset_id} alt="تصویر کارگاه فرابخش"'
        )
        lv = landing_service.create_draft(good, source=LandingVersion.Source.USER)
        assert lv.status == LandingVersion.Status.DRAFT
        assert f"لندینگ {lv.number}" in resume_service.image_usage().get(im.asset_id, [])

        # Cannot delete image used by landing version
        with pytest.raises(resume_service.ResumeError):
            resume_service.delete_image(im.asset_id)

        # Publish and immutable constraint
        pub = landing_service.publish(lv.number)
        assert pub.status == LandingVersion.Status.PUBLISHED
        with pytest.raises(landing_service.LandingError):
            landing_service.delete_version(pub.number)

        # to_site_doc produces WebP variants
        parsed = landing_kit.parse(pub.body)
        site_doc, media = landing_kit.to_site_doc(parsed, resume_service.image_map())
        assert site_doc["blocks"][0]["image"]["variants"]
        assert media

        # Push landing via MockTransport
        def handler(request: httpx.Request):
            if request.url.path.endswith("/media/missing/"):
                return httpx.Response(200, json={"missing": []})
            if request.url.path.endswith("/landing/"):
                return httpx.Response(200, json={"ok": True, "url": "https://fb.example/"})
            return httpx.Response(404)

        with FarabakhshClient(
            "https://fb.example", "tok", transport=httpx.MockTransport(handler)
        ) as cli:
            res = landing_push.push_landing(client=cli)
        assert res["ok"] is True

    def test_panel_landing_page_and_site_page(self, client, django_user_model):
        u = django_user_model.objects.create_superuser("admin", "a@b.com", "pw")
        client.force_login(u)
        assert client.get("/panel/landing/").status_code == 200
        assert client.get("/panel/site/").status_code == 200
