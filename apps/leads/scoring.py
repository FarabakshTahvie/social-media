from datetime import timedelta

STAGE_WEIGHT = {
    "planning": 20,
    "design": 20,
    "structure": 15,
    "unknown": 8,
    "finishing": 5,
    "done": 0,
}


def score(relevance: int, identifier_kinds: set[str], projects: list, now) -> int:
    contact = min(
        20,
        (10 if "phone" in identifier_kinds else 0)
        + (6 if "email" in identifier_kinds else 0)
        + (4 if identifier_kinds & {"website", "instagram", "telegram", "linkedin"} else 0),
    )
    proj_pts = 0.0
    cutoff = now - timedelta(days=180)
    for pr in projects:
        w = float(STAGE_WEIGHT.get(getattr(pr, "stage", "unknown"), 8))
        announced = getattr(pr, "announced_on", None)
        first_seen = getattr(pr, "first_seen_at", None)
        ref = announced if announced is not None else (first_seen.date() if first_seen else None)
        if ref is not None and ref < cutoff.date():
            w /= 2.0
        if w > proj_pts:
            proj_pts = w
    raw = round(0.6 * relevance + contact + proj_pts)
    return max(0, min(100, raw))
