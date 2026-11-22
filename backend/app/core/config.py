from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEV_JWT_SECRET = "dev-change-me"

_PLACEHOLDER_SECRETS = frozenset(
    {
        "change_me_in_env",
        "change_me_app",
        "changeme",
        "password",
        "postgres",
        "generate_a_random_hex_string",
        "generate_a_different_random_hex_string",
        "same_as_POSTGRES_PASSWORD",
    }
)
_MIN_DATASTORE_PASSWORD = 16

_RELAXED_ENVIRONMENTS = frozenset({"development", "demo"})


def _credential_problems(name: str, url: str) -> list[str]:
    try:
        password = urlsplit(url).password
    except ValueError:
        return [f"{name} is not a parseable URL"]
    if not password:
        return [f"{name} must carry a password in production"]
    if password in _PLACEHOLDER_SECRETS:
        return [f"{name} still uses a placeholder password shipped in this repo"]
    if len(password) < _MIN_DATASTORE_PASSWORD:
        return [f"{name} password must be at least {_MIN_DATASTORE_PASSWORD} characters"]
    return []


def _storage_problems(provider: str, settings: "Settings") -> list[str]:
    """What is wrong with the attachment store, for a deployment that is exposed.

    An empty provider is not one of them: attachments off is a legitimate state, and
    the shipped default. The two failures worth refusing to start over are a store
    named but not reachable, and `memory` — which loses every file on restart and is
    not even shared between the API and the worker, so half the uploads would vanish
    the moment a second process touched them.
    """
    if provider == "memory":
        return [
            "STORAGE_PROVIDER=memory keeps files in RAM: they die with the process "
            "and are invisible to the other service"
        ]
    if provider != "r2":
        return []
    missing = [
        name
        for name, value in (
            ("R2_ACCOUNT_ID", settings.r2_account_id),
            ("R2_ACCESS_KEY_ID", settings.r2_access_key_id),
            ("R2_SECRET_ACCESS_KEY", settings.r2_secret_access_key),
            ("R2_BUCKET", settings.r2_bucket),
        )
        if not value
    ]
    if missing:
        return [f"STORAGE_PROVIDER=r2 needs {', '.join(missing)}"]
    return []


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str
    app_database_url: str | None = None
    redis_url: str
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = 43200
    translation_provider: Literal["mock", "claude", "gemini"] = "mock"
    translation_workers: int = 8

    translation_max_in_flight: int = 16

    document_daily_budget_usd: float = 10.0
    """What the whole company may spend translating documents in one day.

    Not a monthly budget divided by thirty, and not an attempt to hold anyone to one.
    It exists to bound a *bad* day: the per-person limit is ten documents an hour, so
    ten people at that limit come to roughly ninety dollars an hour, and nothing above
    them was saying stop. This says stop.

    Ten dollars is around ten of the largest documents we will translate at all, which
    is far past a normal day's work and far short of a runaway. Documents only: message
    translation is automatic and refusing it would break the product rather than guard
    it. Set it in env once there is a month of real figures to set it from.
    """
    translation_force_tier: Literal["", "cheap", "strong"] = ""
    anthropic_api_key: str = ""
    claude_model_cheap: str = "claude-haiku-5-5"
    claude_model_strong: str = "claude-sonnet-5-5"
    qa_anthropic_api_key: str = ""
    qa_bot_model: str = "claude-sonnet-5-5"
    qa_judge_model: str = "claude-opus-5-5"
    gemini_api_key: str = ""
    # Pinned names, never `-latest`: the provider sends `thinking_budget=0`, which the
    # 3.5 flash-lite generation rejects with a 400, and `gemini-flash-lite-latest` moved
    # onto it. Chosen by running real chat lines through each model (2026-11-21).
    gemini_model_cheap: str = "gemini-3.1-flash-lite"
    gemini_model_strong: str = "gemini-3.6-flash"
    sms_provider: Literal["console", "twilio"] = "console"
    # Demo escape hatch: when set, every phone gets this code instead of a random
    # one. It is an authentication bypass — anyone who knows the number and the
    # code signs in as that person. Empty disables it, and it must be emptied
    # again the moment the demo is over.
    demo_verification_code: str = ""
    # Who may sign in: only numbers on the allow-list (true), or anyone with a phone
    # (false). The administration panel is on or off with it.
    invite_only: bool = True
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    stt_provider: Literal["", "openai", "gemini", "mock"] = ""
    stt_api_key: str = ""
    stt_model: str = "gpt-transcribe"
    voice_daily_budget_usd: float = 5.0
    """What the whole company may spend recognising speech in one day.

    The same idea as `document_daily_budget_usd`, and for the same reason: recognising a
    recording is paid for per press, every reader of a message can press, and with open
    sign-up nothing above the per-person limit was saying stop. Five dollars is some
    1100 minutes of audio at today's price — far past a normal day, far short of a
    runaway. Zero switches recognition off for the day without touching the provider.
    """
    storage_provider: Literal["", "r2", "memory"] = ""
    r2_account_id: str = ""
    r2_jurisdiction: Literal["", "eu", "fedramp"] = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    attachment_max_bytes: int = 25 * 1024 * 1024
    sentry_dsn: str = ""
    web_dist_dir: str = ""
    web_csp_enabled: bool = True
    role: Literal["all", "api", "worker"] = "all"

    environment: str = "production"
    cors_origins: Annotated[list[str], NoDecode] = ["*"]
    trusted_proxies: Annotated[list[str], NoDecode] = []

    @field_validator("translation_workers")
    @classmethod
    def _at_least_one_worker(cls, v: int) -> int:
        return max(1, v)

    @field_validator("cors_origins", "trusted_proxies", mode="before")
    @classmethod
    def _split_csv(cls, v: object) -> object:
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("translation_provider", "sms_provider", mode="before")
    @classmethod
    def _provider_names_ignore_case(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("demo_verification_code")
    @classmethod
    def _demo_code_must_look_like_a_code(cls, v: str) -> str:
        if v and not (len(v) == 6 and v.isdigit()):
            raise ValueError("DEMO_VERIFICATION_CODE must be exactly 6 digits, or empty")
        return v

    @field_validator("trusted_proxies")
    @classmethod
    def _reject_wildcard_proxy(cls, v: list[str]) -> list[str]:
        if any(entry in ("*", "0.0.0.0/0", "::/0") for entry in v):
            raise ValueError("TRUSTED_PROXIES must list real proxy IPs, never a wildcard")
        return v

    @property
    def effective_app_database_url(self) -> str:
        """The URL runtime sessions use: the scoped role when configured, else the
        migration URL (single-role fallback)."""
        return self.app_database_url or self.database_url

    @field_validator("stt_provider", mode="before")
    @classmethod
    def _provider_name_is_forgiven(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("voice_daily_budget_usd")
    @classmethod
    def _budget_is_not_negative(cls, value: float) -> float:
        if value < 0:
            raise ValueError("VOICE_DAILY_BUDGET_USD must not be negative")
        return value

    @model_validator(mode="after")
    def _every_recognition_model_has_a_price(self) -> "Settings":
        """In every environment, not only the exposed ones.

        An unpriced model is audio that nobody counts: the daily ceiling and the usage
        screen both work from this table, and a missing row would make the bill
        invisible rather than zero. Caught where it is cheapest, at start-up, and not
        the first time somebody presses "Show text".
        """
        from app.services.transcription.pricing import STT_PRICES_PER_MINUTE

        if self.stt_provider in ("openai", "gemini") and self.stt_model not in STT_PRICES_PER_MINUTE:
            raise ValueError(
                f"STT_MODEL {self.stt_model!r} has no price in STT_PRICES_PER_MINUTE: "
                "add one from the provider's price page before using it"
            )
        if self.stt_provider == "gemini" and not self.stt_model.startswith("gemini"):
            raise ValueError(
                f"STT_MODEL {self.stt_model!r} is not a Gemini model: with "
                "STT_PROVIDER=gemini set STT_MODEL=gemini-3.5-transcribe"
            )
        return self

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> "Settings":
        """Anything not named as relaxed is treated as exposed.

        Allow-list, not deny-list, for the reason `_docs_config` in `main.py` already
        learned once: keyed on `== "production"`, a service named `prod`, `Production`
        or `staging` skipped every check below — weak JWT secret, `CORS_ORIGINS=*`, a
        placeholder database password — and looked perfectly healthy doing it. A typo
        now makes the app stricter instead of blind.

        `demo` is relaxed on purpose and not by accident: it is the tunnel deployment,
        it runs with console SMS, a wildcard origin and one database role, and none of
        that is a mistake there. What is left open — and it is left open knowingly — is
        that a production service named `demo` would also skip the checks. That is the
        same shape of risk as `DEMO_VERIFICATION_CODE` itself, and it was accepted with
        it (see docs/SECURITY.md).
        """
        if self.environment not in _RELAXED_ENVIRONMENTS:
            problems = []
            serves_api = self.role in ("all", "api")
            runs_workers = self.role in ("all", "worker")

            if self.jwt_secret == _DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                problems.append("JWT_SECRET must be a strong random value (>=32 chars)")
            if serves_api:
                if "*" in self.cors_origins:
                    problems.append("CORS_ORIGINS must not be '*'")
                if self.sms_provider == "console":
                    problems.append("SMS_PROVIDER must be a real gateway, not 'console'")
                if self.sms_provider == "twilio" and not (
                    self.twilio_account_sid and self.twilio_auth_token and self.twilio_from_number
                ):
                    problems.append(
                        "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER "
                        "are required when SMS_PROVIDER=twilio"
                    )
            if runs_workers:
                if self.translation_provider == "mock":
                    problems.append("TRANSLATION_PROVIDER must be a real provider, not 'mock'")
                if self.translation_provider == "gemini" and not self.gemini_api_key:
                    problems.append("GEMINI_API_KEY is required when TRANSLATION_PROVIDER=gemini")
                if self.translation_provider == "claude" and not self.anthropic_api_key:
                    problems.append(
                        "ANTHROPIC_API_KEY is required when TRANSLATION_PROVIDER=claude"
                    )
            if runs_workers:
                if self.stt_provider == "mock":
                    problems.append("STT_PROVIDER=mock would show invented transcripts to people")
                if self.stt_provider == "openai" and not self.stt_api_key:
                    problems.append("STT_API_KEY is required when STT_PROVIDER=openai")
                if self.stt_provider == "gemini" and not (self.stt_api_key or self.gemini_api_key):
                    problems.append(
                        "STT_API_KEY or GEMINI_API_KEY is required when STT_PROVIDER=gemini"
                    )
            problems += _storage_problems(self.storage_provider, self)
            problems += _credential_problems("DATABASE_URL", self.database_url)
            if not self.app_database_url:
                problems.append(
                    "APP_DATABASE_URL must be set in production (the scoped role from "
                    "scripts/create-app-role.sql); without it the app runs as the "
                    "database owner"
                )
            elif self.app_database_url == self.database_url:
                problems.append(
                    "APP_DATABASE_URL must be a different role than DATABASE_URL, "
                    "not the same one twice"
                )
            else:
                problems += _credential_problems("APP_DATABASE_URL", self.app_database_url)
            problems += _credential_problems("REDIS_URL", self.redis_url)
            if problems:
                raise ValueError("insecure production config: " + "; ".join(problems))
        return self


def missing_variables(exc: ValidationError) -> list[str]:
    """The environment variables a validation error says are simply absent."""
    return sorted(
        str(error["loc"][0]).upper()
        for error in exc.errors()
        if error["type"] == "missing" and error["loc"]
    )


def _load() -> Settings:
    """Turn "you forgot an environment variable" into one line.

    Pydantic answers a missing variable with forty lines of import traceback ending
    in `Field required`. That is accurate and unreadable, and it is what a fresh
    deployment hits first — a new service starts with every `sync: false` variable
    empty. Anything that is not simply missing keeps its full error: those are
    usually the production safety checks, and they are worth reading in full.
    """
    try:
        return Settings()
    except ValidationError as exc:
        absent = missing_variables(exc)
        if not absent:
            raise
        raise SystemExit(
            "Verba cannot start: no value for " + ", ".join(absent) + ". "
            "Set them in the environment (on Render: the service's Environment tab; "
            "a variable declared with `sync: false` starts out empty)."
        ) from None


settings = _load()
