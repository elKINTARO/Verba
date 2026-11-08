from pydantic import BaseModel, Field

from app.schemas.user import UserRead


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserRead


class PhoneCodeRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=20)
    language: str | None = Field(default=None, max_length=8)


class PhoneVerifyRequest(BaseModel):
    phone: str = Field(min_length=5, max_length=20)
    code: str = Field(min_length=4, max_length=8)


class PhoneAuthResponse(AuthResponse):
    is_new_user: bool
