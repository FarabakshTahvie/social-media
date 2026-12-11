from decimal import Decimal
from types import SimpleNamespace

import pytest

from apps.llm.models import LLMCall
from apps.llm.router import _cost
from apps.llm.types import Usage
from apps.panel.usage import summarize


def model(cached=None, price_in="1.0", price_out="2.0"):
    return SimpleNamespace(
        price_in_per_m=None if price_in is None else Decimal(price_in),
        price_out_per_m=Decimal(price_out),
        price_cached_per_m=None if cached is None else Decimal(cached),
    )


def test_cached_tokens_are_billed_at_the_cached_price():
    u = Usage(
        input_tokens=1_000_000, output_tokens=500_000, reasoning_tokens=0, cached_tokens=900_000
    )
    assert _cost(model(cached="0.1"), u) == Decimal("1.19")  # 0.1 fresh + 0.09 cached + 1.0 output


def test_without_a_cached_price_everything_costs_the_input_price():
    u = Usage(input_tokens=1_000_000, output_tokens=0, reasoning_tokens=0, cached_tokens=900_000)
    assert _cost(model(), u) == Decimal("1")


def test_cached_tokens_never_exceed_the_input():
    u = Usage(input_tokens=100, output_tokens=0, reasoning_tokens=0, cached_tokens=500)
    assert _cost(model(cached="0.5"), u) == Decimal("100") * Decimal("0.5") / Decimal(1_000_000)


def test_unpriced_model_has_no_cost():
    assert _cost(model(price_in=None), Usage(10, 10, 0, 0)) is None


@pytest.mark.django_db
def test_usage_counts_calls_without_a_price():
    LLMCall.objects.create(profile="x", ok=True, cost_usd=None)
    LLMCall.objects.create(profile="x", ok=True, cost_usd=Decimal("0.01"))
    assert summarize()["unpriced"] == 1
