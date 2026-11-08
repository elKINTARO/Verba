from typing import Literal

from pydantic import BaseModel, Field

_EXPO_TOKEN_PATTERN = r"^Expo(nent)?PushToken\[[^\s\]]+\]$"


class DeviceRegister(BaseModel):
    push_token: str = Field(max_length=200, pattern=_EXPO_TOKEN_PATTERN)
    platform: Literal["ios", "android"]


class DeviceUnregister(BaseModel):
    push_token: str = Field(max_length=200, pattern=_EXPO_TOKEN_PATTERN)
