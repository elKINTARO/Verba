import pytest

from app.services.translation.router import CHEAP, STRONG, choose_tier


def test_short_casual_message_routes_cheap():
    assert choose_tier("hey, lunch?") == CHEAP


def test_long_message_routes_strong():
    assert choose_tier("word " * 40) == STRONG


def test_business_vocabulary_routes_strong():
    assert choose_tier("can you send the invoice?") == STRONG


BUSINESS_IN_EVERY_LANGUAGE = [
    ("uk", "Прошу підтвердити рахунок №4471 до кінця тижня."),
    ("en", "Please confirm invoice 4471 by Friday."),
    ("fr", "Merci de confirmer la facture 4471."),
    ("es", "Confirma la factura 4471, por favor."),
    ("de", "Bitte bestätigen Sie die Rechnung 4471."),
    ("pl", "Proszę potwierdzić fakturę 4471."),
    ("ru", "Подтвердите договор до пятницы."),
    ("it", "Conferma la fattura 4471."),
    ("nl", "Bevestig de factuur 4471 graag."),
]


@pytest.mark.parametrize("code,text", BUSINESS_IN_EVERY_LANGUAGE)
def test_business_vocabulary_is_recognised_in_every_language_we_read(code, text):
    assert choose_tier(text) == "strong", code


SMALL_TALK = [
    ("uk", "обід о першій?"),
    ("it", "Incontro alle 5"),
    ("pl", "Mam nagły termin"),
    ("de", "Bis gleich!"),
    ("en", "see you at 5"),
]


@pytest.mark.parametrize("code,text", SMALL_TALK)
def test_ordinary_chatter_still_goes_cheap(code, text):
    assert choose_tier(text) == "cheap", code


def test_business_style_forces_strong_even_when_short():
    assert choose_tier("ok", style="business") == STRONG


def test_whitespace_padding_does_not_inflate_length():
    assert choose_tier("   hi   ") == CHEAP


def test_force_tier_overrides_every_heuristic(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "translation_force_tier", "strong")
    assert choose_tier("ok", "casual") == "strong"
    assert choose_tier("x" * 400, "business") == "strong"

    monkeypatch.setattr(settings, "translation_force_tier", "cheap")
    assert choose_tier("x" * 400, "business") == "cheap"


def test_empty_force_tier_leaves_routing_alone(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "translation_force_tier", "")
    assert choose_tier("ok", "casual") == "cheap"
    assert choose_tier("ok", "business") == "strong"
