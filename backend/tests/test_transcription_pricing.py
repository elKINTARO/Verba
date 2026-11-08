import pytest

from app.core.config import Settings
from app.services.transcription.pricing import STT_PRICES_PER_MINUTE, cost_usd


def test_a_minute_of_the_recommended_model_costs_what_its_price_page_says():
    assert cost_usd("gpt-transcribe", 60_000) == pytest.approx(0.0045)


@pytest.mark.parametrize(
    ("milliseconds", "dollars"),
    [(0, 0.0), (1_000, 0.000075), (23_400, 0.001755), (300_000, 0.0225)],
)
def test_the_cost_follows_the_length_to_the_millisecond(milliseconds, dollars):
    assert cost_usd("gpt-transcribe", milliseconds) == pytest.approx(dollars)


def test_a_model_with_no_price_is_unknown_never_free():
    assert cost_usd("some-model-nobody-priced", 60_000) is None


def test_the_stand_in_is_free_because_it_says_so_not_because_it_is_missing():
    assert STT_PRICES_PER_MINUTE["mock-1"] == 0.0
    assert cost_usd("mock-1", 60_000) == 0.0


def test_the_model_the_app_ships_with_has_a_price():
    assert Settings.model_fields["stt_model"].default in STT_PRICES_PER_MINUTE
