"""Short-lived public URLs of rendered slides, for networks that download the picture themselves (Instagram)."""

from django.conf import settings
from django.core import signing

SALT = "social-slide"
TTL_S = 3600


def public_url(run_id, scene: str, sha256: str) -> str:
    token = signing.dumps(
        {"r": str(run_id), "s": scene, "h": sha256[:16]}, salt=SALT, compress=True
    )
    return f"{settings.PUBLIC_BASE_URL}/public/slide/{token}.jpg"
