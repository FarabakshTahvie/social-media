import functools
import http.server
import io
import threading

import pytest
from PIL import Image

from apps.workflows.assets import AssetError, check_public_url, register_image
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db


@pytest.fixture
def server(tmp_path):
    im = Image.new("RGB", (3000, 1500), (200, 30, 30))
    im.save(tmp_path / "big.png")
    (tmp_path / "fake.jpg").write_bytes(b"not an image")
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(buf, "PNG")
    (tmp_path / "alpha.png").write_bytes(buf.getvalue())
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_register_downloads_resizes_and_dedupes(server, tmp_path):
    run = Run.objects.create(workflow="t")
    a = register_image(
        run.id,
        tmp_path / "job",
        f"{server}/big.png",
        query="q",
        found_by="assets",
        allow_private=True,
    )
    assert a.asset_id.startswith("img_") and a.width == 2400 and a.height == 1200
    assert (tmp_path / "job" / a.path).exists() and a.path.endswith(".jpg")
    assert a.meta["dominant_hex"].startswith("#c") and 0 < a.meta["luminance"] < 1
    assert a.brief()["aspect"] == 2.0
    b = register_image(run.id, tmp_path / "job", f"{server}/big.png", allow_private=True)
    assert b.pk == a.pk  # same image -> same asset id


def test_alpha_png_kept_as_png(server, tmp_path):
    run = Run.objects.create(workflow="t")
    a = register_image(run.id, tmp_path / "j", f"{server}/alpha.png", allow_private=True)
    assert a.path.endswith(".png")


def test_rejects_non_images_and_private_hosts(server, tmp_path):
    run = Run.objects.create(workflow="t")
    with pytest.raises(AssetError):
        register_image(run.id, tmp_path / "j", f"{server}/fake.jpg", allow_private=True)
    with pytest.raises(AssetError, match="non-public"):
        register_image(run.id, tmp_path / "j", f"{server}/big.png")  # loopback blocked by default
    for bad in ["file:///etc/passwd", "ftp://x/y.png", "http://169.254.169.254/latest/meta-data"]:
        with pytest.raises(AssetError):
            check_public_url(bad)
