import datetime as dt
import uuid

from sqlalchemy import event, select, text

from app.models import Chat, ChatMember, Message, MessageTranslation, User

CHEAP = "claude-haiku-4-5"


async def _message(session) -> uuid.UUID:
    author = User(display_name="Author", reading_language="uk", phone=f"+38099{uuid.uuid4().int % 10**7:07d}")
    session.add(author)
    await session.flush()

    chat = Chat(type="direct", direct_key=f"usage-{uuid.uuid4()}")
    session.add(chat)
    await session.flush()
    session.add(ChatMember(chat_id=chat.id, user_id=author.id))

    message = Message(
        chat_id=chat.id, sender_id=author.id, source_lang="uk", original_text="Привіт"
    )
    session.add(message)
    await session.flush()
    return message.id


async def _translation(
    session,
    *,
    lang: str,
    model: str = CHEAP,
    days_ago: int = 0,
    at: dt.datetime | None = None,
    cached: bool = False,
    input_tokens: int = 1_000_000,
    output_tokens: int = 1_000_000,
) -> None:
    message_id = await _message(session)
    session.add(
        MessageTranslation(
            message_id=message_id,
            target_lang=lang,
            translated_text="Hi",
            provider="claude",
            model=model,
            input_tokens=0 if cached else input_tokens,
            output_tokens=0 if cached else output_tokens,
            cached=cached,
            created_at=at or dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago),
        )
    )
    await session.commit()


async def _usage(client, auth, days: int = 30) -> dict:
    return (await client.get(f"/api/admin/usage?days={days}", headers=auth)).json()


async def test_a_row_older_than_the_window_is_not_counted(client, admin, session):
    _, auth = admin
    baseline = (await _usage(client, auth))["translations"]

    await _translation(session, lang="en", days_ago=31)
    assert (await _usage(client, auth))["translations"] == baseline

    await _translation(session, lang="fr", days_ago=0)
    assert (await _usage(client, auth))["translations"] == baseline + 1


async def test_the_window_reaches_back_exactly_as_many_days_as_asked(client, admin, session):
    _, auth = admin
    baseline = (await _usage(client, auth, days=7))["translations"]

    await _translation(session, lang="en", days_ago=7)
    assert (await _usage(client, auth, days=7))["translations"] == baseline

    await _translation(session, lang="fr", days_ago=6)
    assert (await _usage(client, auth, days=7))["translations"] == baseline + 1


async def test_a_priced_model_is_charged_by_its_tokens(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["cost_usd"]

    await _translation(session, lang="de", input_tokens=1_000_000, output_tokens=1_000_000)

    assert (await _usage(client, auth))["cost_usd"] == round(before + 6.00, 4)


async def test_a_cached_translation_costs_nothing_but_counts_as_saved(client, admin, session):
    _, auth = admin
    await _translation(session, lang="pl")  # one paid, so there is a basis
    paid = await _usage(client, auth)

    await _translation(session, lang="it", cached=True)
    with_cache = await _usage(client, auth)

    assert with_cache["cost_usd"] == paid["cost_usd"]
    assert with_cache["saved_usd"] > paid["saved_usd"]
    assert with_cache["cached"] == paid["cached"] + 1


async def test_what_the_cache_saved_is_priced_like_a_call_that_was_really_made(
    client, admin, session
):
    _, auth = admin
    before = await _usage(client, auth)

    await _translation(session, lang="nl", input_tokens=1_000_000, output_tokens=1_000_000)
    await _translation(session, lang="es", cached=True)

    after = await _usage(client, auth)
    cheap = next(m for m in after["models"] if m["model"] == CHEAP)

    assert round(after["saved_usd"] - before["saved_usd"], 4) == round(
        cheap["cost_usd"] / (cheap["translations"] - cheap["cached"]), 4
    )


async def test_a_model_with_no_price_is_shown_apart_and_never_as_free(client, admin, session):
    _, auth = admin
    before = await _usage(client, auth)

    await _translation(session, lang="ru", model="some-model-nobody-priced")

    after = await _usage(client, auth)
    row = next(m for m in after["models"] if m["model"] == "some-model-nobody-priced")

    assert row["cost_usd"] is None
    assert row["translations"] == 1
    assert after["cost_usd"] == before["cost_usd"]
    assert after["unpriced_translations"] == before["unpriced_translations"] + 1


async def test_a_cached_translation_of_an_unpriced_model_is_not_money_we_cannot_account_for(
    client, admin, session
):
    _, auth = admin
    before = (await _usage(client, auth))["unpriced_translations"]

    await _translation(session, lang="ru", model="some-model-nobody-priced", cached=True)

    assert (await _usage(client, auth))["unpriced_translations"] == before


async def test_the_window_has_a_bar_for_every_day_including_the_quiet_ones(client, admin):
    _, auth = admin

    body = await _usage(client, auth, days=7)

    assert len(body["daily"]) == 7
    assert body["daily"][-1]["day"] == dt.datetime.now(dt.timezone.utc).date().isoformat()
    assert body["since"] == body["daily"][0]["day"]


async def test_today_carries_what_was_translated_today(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["daily"][-1]["translations"]

    await _translation(session, lang="en", days_ago=0)

    assert (await _usage(client, auth))["daily"][-1]["translations"] == before + 1


async def test_a_window_longer_than_the_ceiling_is_refused(client, admin):
    _, auth = admin

    assert (await client.get("/api/admin/usage?days=400", headers=auth)).status_code == 422
    assert (await client.get("/api/admin/usage?days=0", headers=auth)).status_code == 422


async def test_the_window_costs_the_same_few_queries_however_long_it_is(client, admin, session):
    _, auth = admin
    for day in range(5):
        await _translation(session, lang="en", days_ago=day)

    statements: list[str] = []

    def record(conn, cursor, statement, *_args):
        statements.append(statement)

    engine = session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        r = await client.get("/api/admin/usage", headers=auth)
    finally:
        event.remove(engine, "before_cursor_execute", record)

    selects = [s for s in statements if s.lstrip().upper().startswith("SELECT")]
    assert r.status_code == 200
    assert len(selects) == 4, selects


async def test_a_one_day_window_still_has_the_shape_the_screen_expects(client, admin):
    _, auth = admin

    body = await _usage(client, auth, days=1)

    assert body["days"] == 1
    assert len(body["daily"]) == 1
    assert body["daily"][0]["day"] == body["since"]


async def test_the_days_add_up_to_the_totals_whatever_the_database_thinks_a_day_is(
    client, admin, session
):
    _, auth = admin
    early = dt.datetime.combine(
        dt.datetime.now(dt.timezone.utc).date(), dt.time(3, 0), tzinfo=dt.timezone.utc
    )
    await _translation(session, lang="en", at=early)
    await session.execute(text("SET LOCAL TIME ZONE 'America/Los_Angeles'"))

    body = await _usage(client, auth, days=1)

    assert sum(day["translations"] for day in body["daily"]) == body["translations"]
    assert round(sum(day["cost_usd"] for day in body["daily"]), 2) == round(body["cost_usd"], 2)


async def _document(
    session,
    *,
    model: str | None = CHEAP,
    status: str = "done",
    days_ago: int = 0,
    input_tokens: int = 1_000_000,
    output_tokens: int = 1_000_000,
) -> None:
    from app.models import Attachment, DocumentTranslation
    from app.services.media import DOCX

    message_id = await _message(session)
    owner = await session.scalar(
        select(Message.sender_id).where(Message.id == message_id)
    )
    attachment = Attachment(
        owner_id=owner,
        message_id=message_id,
        kind="file",
        storage_key=f"att/{uuid.uuid4()}.docx",
        file_name="contract.docx",
        content_type=DOCX,
        size_bytes=40_000,
    )
    session.add(attachment)
    await session.flush()
    session.add(
        DocumentTranslation(
            attachment_id=attachment.id,
            target_lang="en",
            status=status,
            model=model,
            input_tokens=input_tokens if model else 0,
            output_tokens=output_tokens if model else 0,
            created_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago),
        )
    )
    await session.commit()


async def test_a_translated_document_is_counted_with_everything_else(client, admin, session):
    _, auth = admin
    before = await _usage(client, auth)

    await _document(session)

    after = await _usage(client, auth)
    assert after["translations"] == before["translations"] + 1
    assert after["documents"] == before["documents"] + 1


async def test_a_document_is_charged_by_its_tokens_like_a_message(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["cost_usd"]

    await _document(session, input_tokens=1_000_000, output_tokens=1_000_000)

    assert (await _usage(client, auth))["cost_usd"] == round(before + 6.00, 4)


async def test_a_document_shows_up_on_the_day_it_was_translated(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["daily"][-1]["translations"]

    await _document(session, days_ago=0)

    assert (await _usage(client, auth))["daily"][-1]["translations"] == before + 1


async def test_a_document_older_than_the_window_is_not_counted(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["documents"]

    await _document(session, days_ago=31)

    assert (await _usage(client, auth))["documents"] == before


async def test_a_failed_document_still_carries_what_it_spent(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["cost_usd"]

    await _document(session, status="failed", input_tokens=1_000_000, output_tokens=0)

    assert (await _usage(client, auth))["cost_usd"] == round(before + 1.00, 4)


async def test_a_document_still_waiting_has_not_spent_anything_yet(client, admin, session):
    _, auth = admin
    before = await _usage(client, auth)

    await _document(session, status="pending", model=None)

    after = await _usage(client, auth)
    assert after["documents"] == before["documents"]
    assert after["translations"] == before["translations"]


async def test_a_document_never_counts_as_a_cache_hit(client, admin, session):
    _, auth = admin
    before = (await _usage(client, auth))["cached"]

    await _document(session)

    assert (await _usage(client, auth))["cached"] == before


async def _recognised(session, *, ms=60_000, model="gpt-transcribe", days_ago=0, status="done"):
    from app.models import VoiceTranscript

    when = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days_ago)
    session.add(
        VoiceTranscript(
            status=status, model=model, audio_ms=ms, created_at=when, finished_at=when
        )
    )
    await session.commit()


async def test_recognised_speech_shows_in_the_total_and_the_day(client, session, admin):
    _, admin = admin
    before = await _usage(client, admin, 30)
    await _recognised(session, ms=120_000)
    await _recognised(session, ms=60_000, status="empty")

    after = await _usage(client, admin, 30)

    assert after["voice_recordings"] - before["voice_recordings"] == 2
    assert after["voice_seconds"] - before["voice_seconds"] == 180
    assert round(after["voice_cost_usd"] - before["voice_cost_usd"], 4) == round(3 * 0.0045, 4)
    assert round(after["cost_usd"] - before["cost_usd"], 4) == round(3 * 0.0045, 4)
    assert round(after["daily"][-1]["cost_usd"] - before["daily"][-1]["cost_usd"], 4) == round(
        3 * 0.0045, 4
    )


async def test_speech_on_a_model_nobody_priced_is_counted_but_costs_nothing(client, session, admin):
    _, admin = admin
    before = await _usage(client, admin, 30)
    await _recognised(session, model="some-new-model")

    after = await _usage(client, admin, 30)

    assert after["unpriced_voice"] - before["unpriced_voice"] == 1
    assert after["voice_cost_usd"] == before["voice_cost_usd"]


async def test_speech_outside_the_window_is_left_out(client, session, admin):
    _, admin = admin
    before = await _usage(client, admin, 7)
    await _recognised(session, days_ago=20)

    assert (await _usage(client, admin, 7))["voice_recordings"] == before["voice_recordings"]


async def test_the_speech_ceiling_and_the_document_ceiling_do_not_trip_each_other(
    session, monkeypatch
):
    from app.core.config import settings
    from app.services import usage

    await _recognised(session, ms=60 * 60_000)
    monkeypatch.setattr(settings, "voice_daily_budget_usd", 0.01)
    monkeypatch.setattr(settings, "document_daily_budget_usd", 1_000_000.0)

    assert await usage.voice_day_is_spent(session) is True
    assert await usage.the_day_is_spent(session) is False
