import uuid
from types import SimpleNamespace
from urllib.parse import quote

import pytest
from sqlalchemy import func, select

from app.core.errors import AppError, BadRequestError, VoiceTooLongError
from app.models import Attachment
from app.services import attachments as attachments_service
from app.services.storage.factory import object_store

from conftest import signup, tiny_jpeg, tiny_m4a, tiny_webm

LENGTH_HEADER = "x-audio-duration-ms"


async def _send(client, headers, body, content_type, duration="23400", name="voice.m4a"):
    sending = {**headers, "content-type": content_type, "x-file-name": quote(name)}
    if duration is not None:
        sending[LENGTH_HEADER] = duration
    return await client.post("/api/attachments", content=body, headers=sending)


async def _rows(session) -> int:
    return await session.scalar(select(func.count()).select_from(Attachment))


async def test_a_recording_goes_in_with_its_length(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4")

    assert response.status_code == 201
    body = response.json()
    assert body["kind"] == "audio"
    assert body["content_type"] == "audio/mp4"
    assert body["duration_ms"] == 23_400
    assert body["file_name"] == "voice.m4a"
    assert body["width"] is None and body["height"] is None


async def test_a_browser_recording_arrives_with_codecs_in_its_type(client):
    _, headers = await signup(client)

    response = await _send(
        client, headers, tiny_webm(), "audio/webm;codecs=opus", name="voice.webm"
    )

    assert response.status_code == 201
    assert response.json()["content_type"] == "audio/webm"


async def test_the_recording_is_stored_exactly_as_it_was_recorded(client, session):
    _, headers = await signup(client)
    original = tiny_m4a(4096)

    response = await _send(client, headers, original, "audio/mp4")

    row = await session.scalar(
        select(Attachment).where(Attachment.id == uuid.UUID(response.json()["id"]))
    )
    kept, content_type = object_store().objects[row.storage_key]
    assert kept == original
    assert content_type == "audio/mp4"
    assert row.size_bytes == len(original)
    assert row.duration_ms == 23_400


async def test_a_recording_without_a_length_is_refused_and_stores_nothing(client, session):
    _, headers = await signup(client)
    before = await _rows(session)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration=None)

    assert response.status_code == 400
    assert await _rows(session) == before


@pytest.mark.parametrize("duration", ["", "abc", "0", "-5", "1.5", "23400ms", " "])
async def test_a_length_that_is_not_a_whole_positive_number_is_refused(client, duration):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration=duration)

    assert response.status_code == 400


async def test_a_blink_is_not_a_message(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration="499")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "voice_too_short"


async def test_the_shortest_allowed_recording_passes(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration="500")

    assert response.status_code == 201


async def test_five_minutes_and_a_timers_worth_of_drift_pass(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration="301000")

    assert response.status_code == 201


async def test_longer_than_that_is_refused_with_its_own_code(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration="301001")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "voice_too_long"


async def test_a_bad_length_is_refused_before_the_body_is_read():
    seen = []

    async def watched():
        seen.append(1)
        yield tiny_m4a()

    with pytest.raises(VoiceTooLongError):
        await attachments_service.store_upload(
            None,
            object(),
            object(),
            content_type="audio/mp4",
            file_name="voice.m4a",
            chunks=watched(),
            audio_duration_ms="999999",
        )

    assert seen == []


async def test_a_file_bigger_than_its_length_allows_is_refused(client, session):
    _, headers = await signup(client)
    before = await _rows(session)

    response = await _send(client, headers, tiny_m4a(200_000), "audio/mp4", duration="1000")

    assert response.status_code == 400
    assert await _rows(session) == before


async def test_a_file_as_big_as_its_length_allows_passes(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(80_000), "audio/mp4", duration="1000")

    assert response.status_code == 201


async def test_a_recording_over_the_size_ceiling_is_refused_with_the_recording_code(
    client, monkeypatch
):
    _, headers = await signup(client)
    monkeypatch.setattr(attachments_service, "VOICE_MAX_BYTES", 1024)

    response = await _send(client, headers, tiny_m4a(2048), "audio/mp4", duration="60000")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "voice_too_long"


async def test_a_recording_is_held_to_its_own_ceiling_not_the_files(client, monkeypatch):
    _, headers = await signup(client)
    monkeypatch.setattr(attachments_service, "VOICE_MAX_BYTES", 1024)
    monkeypatch.setattr(attachments_service.settings, "attachment_max_bytes", 10_000_000)

    response = await _send(client, headers, tiny_jpeg(size=(400, 400)), "image/jpeg", name="a.jpg")

    assert response.status_code == 201


@pytest.mark.parametrize(
    ("body", "declared", "name"),
    [
        (tiny_jpeg(), "audio/mp4", "voice.m4a"),
        (b"MZ\x90\x00this is a windows binary", "audio/mp4", "voice.m4a"),
        (tiny_m4a(), "audio/webm", "voice.webm"),
        (tiny_webm(), "audio/mp4", "voice.m4a"),
        (tiny_m4a(), "image/jpeg", "voice.jpg"),
    ],
)
async def test_a_recording_is_refused_unless_its_bytes_say_what_it_claims(
    client, session, body, declared, name
):
    _, headers = await signup(client)
    before = await _rows(session)

    response = await _send(client, headers, body, declared, name=name)

    assert response.status_code == 415
    assert await _rows(session) == before


@pytest.mark.parametrize("declared", ["audio/mpeg", "audio/wav", "audio/ogg", "audio/aac", "audio/*"])
async def test_only_the_two_recording_types_we_play_are_accepted(client, declared):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), declared)

    assert response.status_code == 415


async def test_a_photo_ignores_a_length_it_was_never_asked_for(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_jpeg(), "image/jpeg", name="a.jpg", duration="12")

    assert response.status_code == 201
    assert response.json()["duration_ms"] is None


async def test_a_photo_needs_no_length_header(client):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_jpeg(), "image/jpeg", name="a.jpg", duration=None)

    assert response.status_code == 201



@pytest.mark.parametrize("raw", ["\u00b2", "\u0663", "\uff12\uff13\uff14\uff10\uff10"])
def test_digits_from_other_scripts_are_not_a_length(raw):
    with pytest.raises(BadRequestError):
        attachments_service.checked_duration(raw)


async def test_a_superscript_in_the_header_is_a_refusal_not_a_crash(client):
    _, headers = await signup(client)
    sending = {
        **headers,
        "content-type": "audio/mp4",
        "x-file-name": "voice.m4a",
        LENGTH_HEADER: b"\xb2",
    }

    response = await client.post("/api/attachments", content=tiny_m4a(), headers=sending)

    assert response.status_code == 400


async def test_a_size_that_contradicts_the_length_is_refused_from_the_headers():
    read = []

    async def watched():
        read.append(1)
        yield b"x" * 65_536

    with pytest.raises(BadRequestError):
        await attachments_service.store_upload(
            None,
            object(),
            object(),
            content_type="audio/mp4",
            file_name="voice.m4a",
            chunks=watched(),
            content_length=str(10 * 1024 * 1024),
            audio_duration_ms="500",
        )

    assert read == []


async def test_a_size_that_lies_about_itself_stops_the_reading_at_the_room_it_has():
    read = 0

    async def endless():
        nonlocal read
        for _ in range(100):
            read += 1
            yield b"x" * 65_536

    with pytest.raises(BadRequestError):
        await attachments_service.store_upload(
            None,
            object(),
            object(),
            content_type="audio/mp4",
            file_name="voice.m4a",
            chunks=endless(),
            audio_duration_ms="1000",
        )

    assert read <= 3


async def test_a_recording_over_the_ceiling_by_length_alone_still_says_too_long(monkeypatch):
    monkeypatch.setattr(attachments_service, "VOICE_MAX_BYTES", 1024)

    async def chunks():
        yield b"x" * 4096

    with pytest.raises(VoiceTooLongError):
        await attachments_service.store_upload(
            None,
            object(),
            object(),
            content_type="audio/mp4",
            file_name="voice.m4a",
            chunks=chunks(),
            audio_duration_ms="60000",
        )


async def test_recordings_count_against_the_hourly_upload_limit(client, monkeypatch):
    from app.api import deps

    monkeypatch.setattr(deps, "ATTACHMENT_MAX", 2)
    _, headers = await signup(client)

    codes = [
        (await _send(client, headers, tiny_m4a(), "audio/mp4")).status_code for _ in range(3)
    ]

    assert codes == [201, 201, 429]


@pytest.mark.parametrize(
    ("duration", "declared", "body"),
    [
        ("1000", "audio/mp4", tiny_m4a(300_000)),
        ("23400", "audio/mp4", tiny_jpeg()),
    ],
)
async def test_a_refused_recording_gives_its_place_back(duration, declared, body):
    before = attachments_service._in_flight

    async def chunks():
        yield body

    with pytest.raises(AppError):
        await attachments_service.store_upload(
            SimpleNamespace(),
            object(),
            SimpleNamespace(id=uuid.uuid4()),
            content_type=declared,
            file_name="voice.m4a",
            chunks=chunks(),
            audio_duration_ms=duration,
        )

    assert attachments_service._in_flight == before


@pytest.mark.parametrize("digits", [10, 100, 5000])
async def test_a_length_with_a_great_many_digits_is_refused_not_a_crash(client, digits):
    _, headers = await signup(client)

    response = await _send(client, headers, tiny_m4a(), "audio/mp4", duration="9" * digits)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "voice_too_long"


class _StoreThatFails:
    async def put(self, key, data, content_type):
        raise RuntimeError("the store is having a bad minute")


async def test_a_recording_the_store_would_not_take_gives_its_place_back():
    before = attachments_service._in_flight

    async def chunks():
        yield tiny_m4a()

    with pytest.raises(RuntimeError):
        await attachments_service.store_upload(
            SimpleNamespace(),
            _StoreThatFails(),
            SimpleNamespace(id=uuid.uuid4()),
            content_type="audio/mp4",
            file_name="voice.m4a",
            chunks=chunks(),
            audio_duration_ms="23400",
        )

    assert attachments_service._in_flight == before
