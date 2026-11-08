from app.core.config import Settings
from app.services.translation.pricing import MODEL_PRICES, cost_usd


def test_a_model_nobody_priced_costs_nothing_known_rather_than_nothing():
    assert cost_usd("claude-opus-9", 1_000_000, 1_000_000) is None


def test_a_priced_model_is_charged_per_million_tokens():
    assert cost_usd("claude-haiku-4-5", 1_000_000, 1_000_000) == 6.00
    assert cost_usd("claude-sonnet-5", 500_000, 100_000) == 2.00
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 1_000_000) == 12.00
    assert cost_usd("claude-opus-5-5", 1_000_000, 1_000_000) == 24.00


def test_a_translation_that_used_no_tokens_costs_zero_and_is_still_priced():
    assert cost_usd("claude-haiku-4-5", 0, 0) == 0.0


def test_the_models_this_app_ships_with_all_have_a_price():
    fields = Settings.model_fields
    shipped = {fields["claude_model_cheap"].default, fields["claude_model_strong"].default}

    assert shipped <= MODEL_PRICES.keys()


def test_haiku_5_5_is_priced_per_the_published_rate():
    assert cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == 0.60
