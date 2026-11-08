"""What the bots talk about, how each one writes, and which combinations a run uses.

The texts are English because they are instructions to a model, not something a
person reads. Languages and styles come from the app's own Literals, so a language
or style added there is tested without touching this file.
"""

import random
from typing import Literal, get_args

from pydantic import BaseModel

from app.schemas.chat import StylePreference
from app.schemas.user import ReadingLanguage

LANGUAGES: tuple[str, ...] = get_args(ReadingLanguage)
STYLES: tuple[str, ...] = get_args(StylePreference)
GENDERS = ("male", "female", "unspecified")

Gender = Literal["male", "female", "unspecified"]


class Scenario(BaseModel):
    key: str
    brief: str
    goal_a: str
    goal_b: str


class Persona(BaseModel):
    lang: str
    manner: str
    style: str
    gender: Gender
    goal: str


class Setup(BaseModel):
    scenario: str
    brief: str
    a: Persona
    b: Persona
    starts: Literal["a", "b"]


SCENARIOS = (
    Scenario(
        key="rent",
        brief="A tenant and a landlord settle the move-out date and the deposit.",
        goal_a="As the tenant, fix a move-out date and get the full deposit back.",
        goal_b="As the landlord, keep part of the deposit for a stained carpet.",
    ),
    Scenario(
        key="doctor",
        brief="A patient books an appointment with a clinic's receptionist.",
        goal_a="As the patient, get an appointment this week for a pain that keeps coming back.",
        goal_b="As the receptionist, find a slot and learn what the problem is and since when.",
    ),
    Scenario(
        key="interview",
        brief="A job candidate and a hiring manager arrange and discuss an interview.",
        goal_a="As the candidate, learn the salary range and whether remote work is possible.",
        goal_b="As the manager, check the candidate's experience and agree on an interview time.",
    ),
    Scenario(
        key="paperwork",
        brief="Someone asks an acquaintance who works in an office about a residence permit.",
        goal_a="Find out which documents are needed and how long it takes.",
        goal_b="Explain the documents, the deadlines and one step people usually get wrong.",
    ),
    Scenario(
        key="neighbours",
        brief="Two neighbours argue about noise late at night.",
        goal_a="Make the neighbour stop the noise after 22:00, without making an enemy.",
        goal_b="Defend yourself: it was a birthday, and the other side is noisy too.",
    ),
    Scenario(
        key="friends",
        brief="Two friends chat about the weekend, with jokes and teasing.",
        goal_a="Talk the friend into a trip to the sea this weekend.",
        goal_b="Joke around, then agree only if the plan includes good food.",
    ),
    Scenario(
        key="deadline",
        brief="Two colleagues deal with a report that is late.",
        goal_a="Get the colleague's numbers today, because the report is due tomorrow at 9.",
        goal_b="Explain why the numbers are late and negotiate one more day.",
    ),
    Scenario(
        key="delivery",
        brief="A customer and a shop's support agent sort out a wrong delivery.",
        goal_a="Get a refund or an exchange for a jacket delivered in the wrong size.",
        goal_b="Offer an exchange first; a refund only if the customer insists.",
    ),
)

MANNERS = (
    "Literary: careful, complete sentences, rich vocabulary, correct punctuation.",
    "Slang: the everyday slang of your age and city in every message — the words people "
    "really text, not the textbook ones.",
    "Short: abbreviations and shortened words, no capital letters, almost no punctuation, "
    "several thoughts run together in one line.",
    "Typos: you type fast on a phone and never proofread. EVERY message has two to four "
    "real typos — swapped, doubled or missing letters, a wrong letter next to the right "
    "key, a missed space or apostrophe — yet a reader still gets the meaning.",
    "Rambling: long tangled sentences that change direction halfway, with asides.",
    "Regional: words and turns of phrase from one specific region or dialect of your "
    "language, in every message.",
    "Emoji: lots of emoji, some standing in for words, plus exclamation marks.",
)


def plan_pair(focus: str, other: str, count: int = 5, seed: int = 0) -> list[Setup]:
    """`count` conversations between `focus` and `other`, the same for the same seed.

    Two bots per conversation make 2*count slots. Manners and styles are dealt out
    shuffled, so with count >= 4 every manner and every style meets this pair at least
    once. A smaller count (a trial run) simply takes the first slots.
    """
    rng = random.Random(f"{seed}:{focus}:{other}")
    slots = 2 * count
    manners = _dealt(MANNERS, slots, rng)
    styles = _dealt(STYLES, slots, rng)
    scenarios = _dealt(SCENARIOS, count, rng)

    plans = []
    for i, scenario in enumerate(scenarios):
        a = Persona(
            lang=focus,
            manner=manners[2 * i],
            style=styles[2 * i],
            gender=rng.choice(GENDERS),
            goal=scenario.goal_a,
        )
        b = Persona(
            lang=other,
            manner=manners[2 * i + 1],
            style=styles[2 * i + 1],
            gender=rng.choice(GENDERS),
            goal=scenario.goal_b,
        )
        plans.append(
            Setup(
                scenario=scenario.key,
                brief=scenario.brief,
                a=a,
                b=b,
                starts="a" if i % 2 == 0 else "b",
            )
        )
    return plans


def _dealt[T](items: tuple[T, ...], n: int, rng: random.Random) -> list[T]:
    """n items: each one once in shuffled order, then again, until n are dealt."""
    dealt: list[T] = []
    while len(dealt) < n:
        batch = list(items)
        rng.shuffle(batch)
        dealt.extend(batch)
    return dealt[:n]
