class LLMError(Exception):
    """Normalized error raised by every adapter."""

    def __init__(
        self,
        kind: str,
        message: str = "",
        *,
        status: int | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message
        self.status = status
        self.retry_after = retry_after


class BudgetExceeded(Exception):
    """The run spent its token budget. Not an LLMError: no fallback should hide it."""


class AllAttemptsFailed(Exception):
    def __init__(self, attempts: list[dict]):
        super().__init__(f"all attempts failed ({len(attempts)})")
        self.attempts = attempts


# kinds: rate_limit quota overloaded server timeout network auth bad_request content_filter unknown
DEFAULT_ACTIONS = {
    "rate_limit": "next_key",
    "quota": "next_key",
    "overloaded": "next_model",
    "server": "retry_same",
    "timeout": "retry_same",
    "network": "retry_same",
    "auth": "disable_key",
    "bad_request": "fail",
    "content_filter": "next_model",
    "unknown": "next_model",
}
# cooldown seconds applied to a key when the provider says "slow down"
DEFAULT_COOLDOWNS = {"rate_limit": 30, "quota": 3 * 3600}


def decide_action(on_error: dict, err: LLMError) -> str:
    """Priority: exact HTTP status in on_error > kind in on_error > global default."""
    if err.status is not None and str(err.status) in on_error:
        return on_error[str(err.status)]
    if err.kind in on_error:
        return on_error[err.kind]
    return DEFAULT_ACTIONS.get(err.kind, "next_model")
