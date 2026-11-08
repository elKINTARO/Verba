from types import SimpleNamespace

import pytest

from qa.bot import BotError, Seen, next_line, system_prompt
from qa.scenarios import Persona

PERSONA = Persona(
    lang="fr",
    manner="Slang: the everyday slang of your age and city, as people really text.",
    style="casual",
    gender="female",
    goal="Get the full deposit back.",
)
BRIEF = "A tenant and a landlord settle the move-out date and the deposit."


class _Client:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = self

    async def create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text, stop_reason = reply if isinstance(reply, tuple) else (reply, "end_turn")
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            stop_reason=stop_reason,
            usage=SimpleNamespace(input_tokens=100, output_tokens=20),
        )


async def _say(client, seen):
    return await next_line(client, "bot-model", PERSONA, BRIEF, seen)


async def test_the_bot_sees_the_other_side_only_in_translation():
    client = _Client(["ok"])
    seen = [
        Seen(mine=False, text="Bonjour, je vous écris pour la caution"),
        Seen(mine=True, text="salut"),
    ]

    await _say(client, seen + [Seen(mine=False, text="la moquette est tachée")])

    sent = client.requests[0]["messages"]
    assert [(m["role"], m["content"]) for m in sent] == [
        ("user", "Bonjour, je vous écris pour la caution"),
        ("assistant", "salut"),
        ("user", "la moquette est tachée"),
    ]


async def test_a_bot_that_opens_the_chat_is_told_so_instead_of_seeing_nothing():
    client = _Client(["salut"])

    await _say(client, [])

    [first] = client.requests[0]["messages"]
    assert first["role"] == "user" and "You write first" in first["content"]


async def test_the_bot_is_never_told_it_is_being_tested():
    prompt = system_prompt(PERSONA, BRIEF).lower()

    for word in ("translat", "test", "bot", "evaluat", "judge"):
        assert word not in prompt, word


async def test_the_bot_writes_its_own_language_manner_goal_and_gender():
    prompt = system_prompt(PERSONA, BRIEF)

    assert "Write ONLY in French" in prompt
    assert PERSONA.manner in prompt and PERSONA.goal in prompt and BRIEF in prompt
    assert "You are a woman" in prompt


async def test_an_unspecified_gender_says_nothing_about_it():
    prompt = system_prompt(PERSONA.model_copy(update={"gender": "unspecified"}), BRIEF)

    assert "You are a man" not in prompt and "You are a woman" not in prompt


async def test_end_is_read_as_the_end_of_the_conversation():
    turn = await _say(_Client(["d'accord, à lundi alors\n<END>"]), [])

    assert turn.done and turn.text == "d'accord, à lundi alors"


async def test_end_alone_leaves_no_line_behind():
    turn = await _say(_Client(["<END>"]), [])

    assert turn.done and turn.text is None


async def test_an_ordinary_line_does_not_end_anything():
    turn = await _say(_Client(["t'es sérieux là ?"]), [])

    assert not turn.done and turn.text == "t'es sérieux là ?"
    assert (turn.input_tokens, turn.output_tokens) == (100, 20)


async def test_one_failure_is_retried():
    client = _Client([RuntimeError("529"), "ok"])

    turn = await _say(client, [])

    assert turn.text == "ok" and len(client.requests) == 2


async def test_two_failures_give_up():
    with pytest.raises(BotError):
        await _say(_Client([RuntimeError("529"), RuntimeError("529")]), [])


async def test_the_model_is_never_told_to_stop_thinking():
    client = _Client(["ok"])

    await _say(client, [])

    assert "thinking" not in client.requests[0]
    assert client.requests[0]["model"] == "bot-model"


async def test_an_empty_reply_is_retried_not_read_as_the_end():
    client = _Client(["", "ok"])

    turn = await _say(client, [])

    assert turn.text == "ok" and not turn.done and len(client.requests) == 2


async def test_two_empty_replies_give_up_instead_of_ending_the_talk():
    with pytest.raises(BotError):
        await _say(_Client(["  \n", ""]), [])


async def test_the_reason_for_giving_up_is_kept_but_kept_short():
    with pytest.raises(BotError) as caught:
        await _say(_Client([RuntimeError("x" * 5000), RuntimeError("x" * 5000)]), [])

    assert str(caught.value).startswith("RuntimeError: xxx") and len(str(caught.value)) <= 300


async def test_a_reply_cut_off_at_the_token_limit_is_asked_for_again():
    client = _Client([("Je voulais vous dire que la moquette", "max_tokens"), "ok"])

    turn = await _say(client, [])

    assert turn.text == "ok" and len(client.requests) == 2


async def test_the_bot_is_asked_to_keep_its_messages_messenger_short():
    assert "Messenger messages are short" in system_prompt(PERSONA, BRIEF)


async def test_a_reply_that_had_to_be_asked_again_is_still_paid_for():
    turn = await _say(_Client(["", "ok"]), [])

    assert (turn.input_tokens, turn.output_tokens) == (200, 40)


async def test_two_unusable_replies_give_up_and_carry_their_cost():
    with pytest.raises(BotError) as caught:
        await _say(_Client(["", ("half a sent", "max_tokens")]), [])

    assert (caught.value.input_tokens, caught.value.output_tokens) == (200, 40)


async def test_a_call_that_never_came_back_costs_nothing_to_count():
    turn = await _say(_Client([RuntimeError("timeout"), "ok"]), [])

    assert (turn.input_tokens, turn.output_tokens) == (100, 20)


async def test_the_bot_keeps_its_manner_in_every_message_not_only_the_first():
    prompt = system_prompt(PERSONA, BRIEF)

    assert "Keep that way of writing in EVERY message" in prompt
