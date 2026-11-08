import datetime as dt

import pytest

from app.core.config import settings
from app.models import VoiceTranscript
from app.services import usage
from app.services.transcription.pricing import STT_PRICES_PER_MINUTE

MINUTE = 60_000
PRICE = STT_PRICES_PER_MINUTE["gpt-transcribe"]
DEAREST = max(STT_PRICES_PER_MINUTE.values())


def _today(hour: int = 12) -> dt.datetime:
    now = dt.datetime.now(dt.timezone.utc)
    return now.replace(hour=hour, minute=0, second=0, microsecond=0)


def _yesterday() -> dt.datetime:
    return _today() - dt.timedelta(days=1)


async def _grew_by(session, **row) -> float:
    before = await usage.voice_spent_today(session)
    session.add(VoiceTranscript(attachment_id=None, **row))
    await session.commit()
    return await usage.voice_spent_today(session) - before


async def test_a_minute_of_the_priced_model_adds_its_price(session):
    grew = await _grew_by(session, status="done", model="gpt-transcribe", audio_ms=MINUTE)

    assert grew == pytest.approx(PRICE)


async def test_a_row_that_never_got_an_audio_length_weighs_nothing(session):
    assert await _grew_by(session, status="pending") == 0
    assert await _grew_by(session, status="failed", model="gpt-transcribe") == 0


async def test_the_stand_in_is_free(session):
    assert await _grew_by(session, status="done", model="mock-1", audio_ms=MINUTE) == 0


@pytest.mark.parametrize("model", [None, "a-model-nobody-priced"])
async def test_audio_of_an_unpriced_model_is_charged_at_the_dearest_price_never_free(
    session, model
):
    grew = await _grew_by(session, status="done", model=model, audio_ms=MINUTE)

    assert grew == pytest.approx(DEAREST)
    assert grew > 0


async def test_yesterdays_audio_is_not_todays_money(session):
    grew = await _grew_by(
        session,
        status="done",
        model="gpt-transcribe",
        audio_ms=MINUTE,
        created_at=_yesterday(),
        finished_at=_yesterday(),
    )

    assert grew == 0


async def test_a_retry_that_finished_today_is_todays_money_whenever_it_was_ordered(session):
    grew = await _grew_by(
        session,
        status="done",
        model="gpt-transcribe",
        audio_ms=MINUTE,
        created_at=_yesterday(),
        finished_at=_today(),
    )

    assert grew == pytest.approx(PRICE)


async def test_a_row_that_has_not_finished_counts_from_the_day_it_was_made(session):
    today = await _grew_by(
        session, status="failed", model="gpt-transcribe", audio_ms=MINUTE, created_at=_today()
    )
    yesterday = await _grew_by(
        session, status="failed", model="gpt-transcribe", audio_ms=MINUTE, created_at=_yesterday()
    )

    assert today == pytest.approx(PRICE)
    assert yesterday == 0


async def test_the_ceiling_itself_is_already_too_much(session, monkeypatch):
    await _grew_by(session, status="done", model="gpt-transcribe", audio_ms=MINUTE)
    spent = await usage.voice_spent_today(session)

    monkeypatch.setattr(settings, "voice_daily_budget_usd", spent)
    assert await usage.voice_day_is_spent(session) is True

    monkeypatch.setattr(settings, "voice_daily_budget_usd", spent + 0.000001)
    assert await usage.voice_day_is_spent(session) is False


async def test_a_ceiling_of_zero_is_always_spent(session, monkeypatch):
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0)

    assert await usage.voice_day_is_spent(session) is True
