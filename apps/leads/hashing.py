import hashlib

from apps.leads.names import norm_fa

NEAR_DUP_DISTANCE = 3
_MAX_TOKENS = 5000


def content_hash(text: str) -> str:
    normalized = " ".join((text or "").lower().split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def simhash(text: str) -> int:
    tokens = norm_fa(text).split()[:_MAX_TOKENS]
    if not tokens:
        return 0
    weights = [0] * 64
    for tok in tokens:
        val = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
        for bit in range(64):
            weights[bit] += 1 if (val >> bit) & 1 else -1
    out = 0
    for bit, w in enumerate(weights):
        if w > 0:
            out |= 1 << bit
    if out >= (1 << 63):
        out -= 1 << 64
    return out


def hamming(a: int, b: int) -> int:
    return ((a ^ b) & ((1 << 64) - 1)).bit_count()


def near_duplicate(
    sh: int, others: list[tuple[int, int]], exclude_id: int | None = None
) -> int | None:
    for pid, osh in others:
        if exclude_id is not None and pid == exclude_id:
            continue
        if osh is not None and hamming(sh, osh) <= NEAR_DUP_DISTANCE:
            return pid
    return None
