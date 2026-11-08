from typing import Literal, get_args

Emoji = Literal["👍", "❤️", "😂", "😮", "😢", "🙏"]

REACTIONS: tuple[str, ...] = get_args(Emoji)
