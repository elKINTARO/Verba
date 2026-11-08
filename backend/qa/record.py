"""What a run leaves behind: every conversation, its verdict, and what it all cost.

One JSON file per run (`runs/<date>-<lang>/run.json`) is the source the report is
rendered from, and the source a replay compares against. Nothing here is computed
twice: the report reads tokens, the prices come from pricing.py at render time.
"""

import datetime as dt
from typing import Literal

from pydantic import BaseModel

from qa.conversation import Conversation
from qa.judge import Judged


class Entry(BaseModel):
    key: str
    """Stable across a run and its replays: `<seed>-<lang a>-<lang b>-<n>`."""
    conversation: Conversation
    judged: Judged | None = None
    judge_error: str | None = None
    failed_judge_input_tokens: int = 0
    failed_judge_output_tokens: int = 0


class Run(BaseModel):
    started_at: dt.datetime
    focus: str
    seed: int
    replay: bool = False
    bot_model: str
    judge_model: str
    translation_models: tuple[str, str]
    """(cheap, strong) as configured for this run."""
    force_tier: str = ""
    """TRANSLATION_FORCE_TIER at run time. Anything but "" means not what production does."""
    prices: dict[str, tuple[float, float]] = {}
    """$ per million tokens (input, output) for every model the run used, as they were
    on the day: a report rendered again a year later must show what was paid then."""
    planned: int = 0
    """Conversations the run meant to hold. Fewer entries than this means it stopped early."""
    stopped: Literal["budget", "failures", "interrupted"] | None = None
    stop_detail: str | None = None
    entries: list[Entry] = []
