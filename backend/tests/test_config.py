import pytest

from app.core.config import Settings

_BASE = {
    "database_url": "postgresql+asyncpg://u:p@h:5432/db",
    "redis_url": "redis://h:6379/0",
    "storage_provider": "",
    "_env_file": None,
}
_STRONG_SECRET = "x" * 32
_STRONG_PW = "b" * 24
_PROD_URLS = {
    "database_url": f"postgresql+asyncpg://owner:{_STRONG_PW}@h:5432/db",
    "app_database_url": f"postgresql+asyncpg://verba_app:{_STRONG_PW}@h:5432/db",
    "redis_url": f"redis://:{_STRONG_PW}@h:6379/0",
    "_env_file": None,
}
_TWILIO = {
    "twilio_account_sid": "AC_sid",
    "twilio_auth_token": "auth_token",
    "twilio_from_number": "+15005550006",
}


def test_cors_origins_parsed_from_comma_string():
    s = Settings(cors_origins="https://a.com, https://b.com", **_BASE)
    assert s.cors_origins == ["https://a.com", "https://b.com"]


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings(environment="production", jwt_secret=_STRONG_SECRET, cors_origins=["*"], **_BASE)


def test_the_jwt_algorithm_cannot_be_changed_from_the_environment():
    for algorithm in ("none", "RS256", "hs256"):
        with pytest.raises(ValueError, match="jwt_algorithm"):
            Settings(jwt_algorithm=algorithm, **_BASE)


def test_production_rejects_weak_jwt_secret():
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(
            environment="production",
            jwt_secret="dev-change-me",
            cors_origins=["https://a.com"],
            **_BASE,
        )


def test_production_rejects_console_sms_provider():
    with pytest.raises(ValueError, match="SMS_PROVIDER"):
        Settings(
            environment="production",
            jwt_secret=_STRONG_SECRET,
            cors_origins=["https://a.com"],
            sms_provider="console",
            **_BASE,
        )


def test_production_rejects_gemini_without_key():
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(
            environment="production",
            jwt_secret=_STRONG_SECRET,
            cors_origins=["https://a.com"],
            sms_provider="twilio",
            translation_provider="gemini",
            gemini_api_key="",
            **_BASE,
        )


def test_production_rejects_stub_or_unimplemented_translation_provider():
    for provider in ("mock", "claude"):
        with pytest.raises(ValueError, match="TRANSLATION_PROVIDER"):
            Settings(
                environment="production",
                jwt_secret=_STRONG_SECRET,
                cors_origins=["https://a.com"],
                sms_provider="twilio",
                translation_provider=provider,
                **_BASE,
            )


def test_valid_production_config_boots():
    s = Settings(
        environment="production",
        jwt_secret=_STRONG_SECRET,
        cors_origins=["https://a.com"],
        sms_provider="twilio",
        translation_provider="gemini",
        gemini_api_key="a-key",
        storage_provider="",
        **_TWILIO,
        **_PROD_URLS,
    )
    assert s.environment == "production"


def test_production_rejects_twilio_without_credentials():
    with pytest.raises(ValueError, match="TWILIO_AUTH_TOKEN"):
        Settings(
            environment="production",
            jwt_secret=_STRONG_SECRET,
            cors_origins=["https://a.com"],
            sms_provider="twilio",
            translation_provider="gemini",
            gemini_api_key="a-key",
            twilio_account_sid="AC_sid",
            twilio_auth_token="",
            twilio_from_number="+15005550006",
            **_PROD_URLS,
        )


def _prod(**overrides):
    return {
        "environment": "production",
        "jwt_secret": _STRONG_SECRET,
        "cors_origins": ["https://a.com"],
        "sms_provider": "twilio",
        "translation_provider": "gemini",
        "gemini_api_key": "a-key",
        "storage_provider": "",
        **_TWILIO,
        **_PROD_URLS,
        **overrides,
    }


def test_production_rejects_redis_without_a_password():
    with pytest.raises(ValueError, match="REDIS_URL"):
        Settings(**_prod(redis_url="redis://h:6379/0"))


def test_production_rejects_a_database_url_without_a_password():
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(**_prod(database_url="postgresql+asyncpg://u@h:5432/db"))


def test_production_rejects_a_shipped_placeholder_password():
    with pytest.raises(ValueError, match="placeholder"):
        Settings(**_prod(database_url="postgresql+asyncpg://u:change_me_in_env@h:5432/db"))


def test_production_rejects_a_short_datastore_password():
    with pytest.raises(ValueError, match="at least"):
        Settings(**_prod(redis_url="redis://:short@h:6379/0"))


def test_production_refuses_to_run_as_the_database_owner():
    for unset in (None, ""):
        with pytest.raises(ValueError, match="APP_DATABASE_URL"):
            Settings(**_prod(app_database_url=unset))


def test_production_refuses_the_same_role_twice():
    same = f"postgresql+asyncpg://owner:{_STRONG_PW}@h:5432/db"

    with pytest.raises(ValueError, match="different role"):
        Settings(**_prod(database_url=same, app_database_url=same))


def test_production_checks_the_scoped_role_url_too():
    with pytest.raises(ValueError, match="APP_DATABASE_URL"):
        Settings(**_prod(app_database_url="postgresql+asyncpg://verba_app@h:5432/db"))


def test_a_production_error_never_echoes_the_password():
    secret = "s3cr3t-do-not-leak-me"
    with pytest.raises(ValueError) as excinfo:
        Settings(**_prod(redis_url=f"redis://:{secret}@h:6379/0", jwt_secret="dev-change-me"))
    assert secret not in str(excinfo.value)


def test_development_still_accepts_passwordless_local_urls():
    s = Settings(**_BASE)
    assert s.environment == "development"


def test_development_allows_dev_defaults():
    s = Settings(environment="development", **_BASE)
    assert s.cors_origins == ["*"]


def test_app_database_url_falls_back_to_the_migration_url_when_unset():
    s = Settings(app_database_url=None, **_BASE)
    assert s.effective_app_database_url == s.database_url


def test_app_database_url_is_used_when_set():
    scoped = "postgresql+asyncpg://verba_app:pw@h:5432/db"
    s = Settings(app_database_url=scoped, **_BASE)
    assert s.effective_app_database_url == scoped
    assert s.effective_app_database_url != s.database_url


def test_docs_are_enabled_in_development_only():
    from app.main import _docs_config

    off = {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert _docs_config("development") == {}
    for deployed in ("production", "demo", "staging", "prod"):
        assert _docs_config(deployed) == off, f"{deployed} must not serve docs"


def test_production_rejects_a_store_it_cannot_reach():
    with pytest.raises(ValueError, match="R2_SECRET_ACCESS_KEY"):
        Settings(
            **_prod(
                storage_provider="r2",
                r2_account_id="acct",
                r2_access_key_id="key",
                r2_secret_access_key="",
                r2_bucket="verba",
            )
        )


def test_production_names_every_missing_store_credential_at_once():
    with pytest.raises(ValueError) as failure:
        Settings(**_prod(storage_provider="r2"))

    message = str(failure.value)
    for name in ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"):
        assert name in message


def test_production_refuses_to_keep_files_in_memory():
    with pytest.raises(ValueError, match="STORAGE_PROVIDER=memory"):
        Settings(**_prod(storage_provider="memory"))


def test_production_is_happy_with_attachments_switched_off():
    s = Settings(**_prod(storage_provider=""))

    assert s.storage_provider == ""


def test_a_configured_store_boots():
    s = Settings(
        **_prod(
            storage_provider="r2",
            r2_account_id="acct",
            r2_access_key_id="key",
            r2_secret_access_key="secret",
            r2_bucket="verba",
        )
    )

    assert s.storage_provider == "r2"


def test_a_store_error_never_echoes_the_secret():
    secret = "r2-secret-do-not-leak-me"
    with pytest.raises(ValueError) as failure:
        Settings(
            **_prod(
                storage_provider="r2",
                r2_account_id="acct",
                r2_access_key_id="key",
                r2_secret_access_key=secret,
                r2_bucket="",
            )
        )

    assert secret not in str(failure.value)


def test_the_size_limit_ships_at_twenty_five_megabytes():
    assert Settings.model_fields["attachment_max_bytes"].default == 25 * 1024 * 1024


@pytest.mark.parametrize("name", ["prod", "Production", "staging", "production ", "live"])
def test_an_unrecognised_environment_name_is_treated_as_exposed(name):
    with pytest.raises(ValueError, match="insecure production config"):
        Settings(environment=name, jwt_secret="short", cors_origins=["*"], **_BASE)


@pytest.mark.parametrize("name", ["development", "demo"])
def test_only_the_two_named_environments_are_relaxed(name):
    s = Settings(environment=name, cors_origins=["*"], **_BASE)

    assert s.jwt_secret == "dev-change-me"


def test_a_missing_environment_variable_is_treated_as_exposed(monkeypatch):
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.setenv("ENVIROMENT", "development")
    with pytest.raises(ValueError, match="insecure production config"):
        Settings(jwt_secret="short", cors_origins=["*"], **_BASE)


@pytest.mark.parametrize(
    "field, value",
    [
        ("translation_provider", "anthropic"),
        ("translation_provider", ""),
        ("sms_provider", "twillio"),
        ("sms_provider", ""),
    ],
)
def test_an_unknown_provider_name_refuses_to_start(field, value):
    with pytest.raises(ValueError, match=field):
        Settings(environment="development", **{field: value}, **_BASE)


def test_provider_names_ignore_case_and_stray_spaces():
    s = Settings(
        environment="development", translation_provider=" Claude", sms_provider="TWILIO", **_BASE
    )
    assert (s.translation_provider, s.sms_provider) == ("claude", "twilio")


def test_production_rejects_speech_recognition_without_its_key():
    with pytest.raises(ValueError, match="STT_API_KEY"):
        Settings(**_prod(stt_provider="openai", stt_api_key=""))


def test_production_rejects_a_stand_in_recogniser():
    with pytest.raises(ValueError, match="STT_PROVIDER=mock"):
        Settings(**_prod(stt_provider="mock"))


def test_production_is_happy_with_speech_recognition_switched_off():
    assert Settings(**_prod(stt_provider="")).stt_provider == ""


def test_a_configured_recogniser_boots():
    s = Settings(**_prod(stt_provider="openai", stt_api_key="sk-a-key"))

    assert (s.stt_provider, s.stt_model) == ("openai", "gpt-transcribe")


def test_the_api_half_does_not_need_the_key_the_worker_uses():
    s = Settings(**_prod(role="api", stt_provider="openai", stt_api_key=""))

    assert s.stt_provider == "openai"


def test_the_worker_half_does():
    with pytest.raises(ValueError, match="STT_API_KEY"):
        Settings(**_prod(role="worker", stt_provider="openai", stt_api_key=""))


def test_gemini_speech_recognition_boots_on_the_translation_key():
    s = Settings(
        **_prod(stt_provider="gemini", stt_model="gemini-3.5-transcribe", gemini_api_key="a-key")
    )

    assert (s.stt_provider, s.stt_model) == ("gemini", "gemini-3.5-transcribe")


def test_gemini_speech_recognition_boots_on_a_key_of_its_own():
    s = Settings(
        **_prod(stt_provider="gemini", stt_model="gemini-3.5-transcribe", stt_api_key="a-key")
    )

    assert s.stt_provider == "gemini"


def test_production_rejects_gemini_speech_recognition_without_any_key():
    with pytest.raises(ValueError, match="STT_API_KEY or GEMINI_API_KEY"):
        Settings(
            **_prod(
                stt_provider="gemini",
                stt_model="gemini-3.5-transcribe",
                translation_provider="claude",
                anthropic_api_key="a-key",
                gemini_api_key="",
            )
        )


def test_the_api_half_does_not_need_the_gemini_key_the_worker_uses():
    s = Settings(**_prod(role="api", stt_provider="gemini", stt_model="gemini-3.5-transcribe"))

    assert s.stt_provider == "gemini"


def test_gemini_left_on_the_openai_default_model_stops_the_start_in_any_environment():
    with pytest.raises(ValueError, match="not a Gemini model"):
        Settings(**_BASE, environment="development", stt_provider="gemini", gemini_api_key="a-key")


@pytest.mark.parametrize("environment", ["production", "development"])
def test_an_unpriced_gemini_model_stops_the_start_in_any_environment(environment):
    with pytest.raises(ValueError, match="no price"):
        Settings(
            **_prod(
                environment=environment,
                stt_provider="gemini",
                stt_model="gemini-9-unpriced",
                gemini_api_key="a-key",
            )
        )


@pytest.mark.parametrize("environment", ["production", "development"])
def test_a_model_nobody_priced_stops_the_start_in_any_environment(environment):
    with pytest.raises(ValueError, match="no price"):
        Settings(
            **_prod(
                environment=environment,
                stt_provider="openai",
                stt_api_key="sk-a-key",
                stt_model="some-model-nobody-priced",
            )
        )


def test_an_error_about_recognition_never_echoes_the_key():
    secret = "sk-do-not-leak-this-key"
    with pytest.raises(ValueError) as failure:
        Settings(**_prod(stt_provider="openai", stt_api_key=secret, stt_model="unpriced"))

    assert secret not in str(failure.value)


def test_recognition_ships_with_a_daily_ceiling_of_five_dollars():
    assert Settings.model_fields["voice_daily_budget_usd"].default == 5.0


def test_a_negative_ceiling_is_refused():
    with pytest.raises(ValueError, match="VOICE_DAILY_BUDGET_USD"):
        Settings(**_BASE, voice_daily_budget_usd=-1)


@pytest.mark.parametrize("written", ["OpenAI", " openai ", "OPENAI"])
def test_the_provider_name_is_forgiven_its_case_and_spaces(written):
    s = Settings(**_BASE, stt_provider=written, stt_api_key="sk-a-key")

    assert s.stt_provider == "openai"


def test_a_provider_nobody_wrote_still_stops_the_start():
    with pytest.raises(ValueError, match="stt_provider"):
        Settings(**_BASE, stt_provider="whisperx")

