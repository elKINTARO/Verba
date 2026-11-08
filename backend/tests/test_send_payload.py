import uuid

import pytest
from pydantic import ValidationError

from app.schemas.ws import SendMessagePayload

CHAT = uuid.uuid4()
FILE = uuid.uuid4()


def _payload(**overrides) -> dict:
    return {"chat_id": CHAT, "client_msg_id": "c1", **overrides}


def test_text_alone_is_a_message():
    payload = SendMessagePayload(**_payload(text="Привіт"))

    assert payload.text == "Привіт"
    assert payload.attachment_id is None


def test_a_file_alone_is_a_message():
    payload = SendMessagePayload(**_payload(attachment_id=FILE))

    assert payload.text == ""
    assert payload.attachment_id == FILE


def test_a_file_with_a_caption_is_a_message():
    payload = SendMessagePayload(**_payload(text="ось звіт", attachment_id=FILE))

    assert (payload.text, payload.attachment_id) == ("ось звіт", FILE)


def test_neither_is_not_a_message():
    with pytest.raises(ValidationError, match="text or an attachment"):
        SendMessagePayload(**_payload())


@pytest.mark.parametrize("blank", ["", "   ", "\n\n", "​​"])
def test_blank_text_with_no_file_is_still_refused(blank):
    with pytest.raises(ValidationError, match="text or an attachment"):
        SendMessagePayload(**_payload(text=blank))


@pytest.mark.parametrize("blank", ["   ", "\n\n", "​​"])
def test_blank_text_beside_a_file_becomes_no_text_at_all(blank):
    payload = SendMessagePayload(**_payload(text=blank, attachment_id=FILE))

    assert payload.text == ""


def test_text_is_still_trimmed():
    assert SendMessagePayload(**_payload(text="  Привіт  ")).text == "Привіт"


def test_text_is_still_capped():
    with pytest.raises(ValidationError):
        SendMessagePayload(**_payload(text="x" * 4001))


def test_an_attachment_id_must_be_an_id():
    with pytest.raises(ValidationError):
        SendMessagePayload(**_payload(text="hi", attachment_id="../../etc/passwd"))
