import pytest
from pydantic import ValidationError

from signalops.infrastructure.settings import Settings


def test_settings_reject_invalid_dependency_timeout() -> None:
    with pytest.raises(ValidationError):
        Settings(dependency_timeout_seconds=0)  # type: ignore[call-arg]


def test_settings_have_safe_local_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "development"
    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert settings.product_name == "IncidentLoom"
    assert settings.application_name == "IncidentLoom API"
    assert "Evidence-grounded" in settings.product_tagline


def test_settings_reject_deterministic_ai_in_production() -> None:
    with pytest.raises(ValidationError, match="production AI provider"):
        Settings(
            _env_file=None,
            environment="production",
            access_token_secret="x" * 32,
            cookie_secure=True,
            cookie_samesite="none",
            cors_origins=["https://app.incidentloom.example"],
            embedding_provider="openai",
            embedding_openai_api_key="configured",
            ai_provider="deterministic",
        )


def test_settings_require_key_for_openai_ai_provider() -> None:
    with pytest.raises(ValidationError, match="SIGNALOPS_AI_OPENAI_API_KEY"):
        Settings(_env_file=None, ai_provider="openai")


def deployed_settings(**changes: object) -> dict[str, object]:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "demo",
        "demo_mode": True,
        "access_token_secret": "x" * 32,
        "cookie_secure": True,
        "cookie_samesite": "none",
        "cors_origins": ["https://app.incidentloom.example"],
    }
    values.update(changes)
    return values


def test_demo_settings_require_responder_identity() -> None:
    with pytest.raises(ValidationError, match="never be an admin"):
        Settings(**deployed_settings(demo_user_role="admin"))  # type: ignore[arg-type]


def test_settings_reject_wildcard_credentialed_cors() -> None:
    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings(_env_file=None, cors_origins=["*"])


def test_demo_settings_reject_insecure_cookie() -> None:
    with pytest.raises(ValidationError, match="Secure cookies"):
        Settings(**deployed_settings(cookie_secure=False))  # type: ignore[arg-type]


def test_demo_settings_reject_localhost_origin() -> None:
    with pytest.raises(ValidationError, match="Localhost CORS"):
        Settings(  # type: ignore[arg-type]
            **deployed_settings(cors_origins=["http://localhost:3000"])
        )


def test_gemini_settings_validation_and_secret_redaction() -> None:
    with pytest.raises(ValidationError, match="SIGNALOPS_EMBEDDING_GEMINI_API_KEY"):
        Settings(_env_file=None, embedding_provider="gemini", embedding_dimensions=768)

    with pytest.raises(ValidationError, match="SIGNALOPS_EMBEDDING_VERSION"):
        Settings(
            _env_file=None,
            embedding_provider="gemini",
            embedding_gemini_api_key="AIzaTestSecretValue",  # type: ignore[arg-type]
            embedding_dimensions=768,
            embedding_version="openai-text-embedding-3-small-v1",
        )

    with pytest.raises(ValidationError, match="SIGNALOPS_EMBEDDING_VERSION"):
        Settings(
            _env_file=None,
            embedding_provider="gemini",
            embedding_gemini_model="gemini-embedding-2",
            embedding_gemini_api_key="AIzaTestSecretValue",  # type: ignore[arg-type]
            embedding_dimensions=768,
            embedding_version="gemini-embedding-001-v1-768",
        )

    with pytest.raises(ValidationError, match="between 128 and 3072"):
        Settings(
            _env_file=None,
            embedding_provider="gemini",
            embedding_gemini_api_key="AIzaTestSecretValue",  # type: ignore[arg-type]
            embedding_dimensions=64,
            embedding_version="gemini-embedding-2-v1-64",
        )

    valid = Settings(
        _env_file=None,
        embedding_provider="gemini",
        embedding_gemini_api_key="AIzaTestSecretValue",  # type: ignore[arg-type]
        embedding_dimensions=768,
        embedding_version="gemini-embedding-2-v1-768",
    )
    assert "AIzaTestSecretValue" not in repr(valid)


def test_openai_groq_settings_validation_and_secret_redaction() -> None:
    with pytest.raises(ValidationError, match="SIGNALOPS_AI_OPENAI_API_KEY"):
        Settings(_env_file=None, ai_provider="openai", ai_openai_api_key="")  # type: ignore[arg-type]

    valid = Settings(
        _env_file=None,
        ai_provider="openai",
        ai_openai_api_key="gsk_SecretValue123456",  # type: ignore[arg-type]
        ai_openai_model="openai/gpt-oss-20b",
        ai_openai_base_url="https://api.groq.com/openai/v1",
    )
    assert "gsk_SecretValue123456" not in repr(valid)
    assert valid.ai_openai_api_key is not None
    assert valid.ai_openai_api_key.get_secret_value() == "gsk_SecretValue123456"
    assert valid.in_process_worker_enabled is False
    assert valid.in_process_worker_poll_interval_seconds == 5.0
    assert valid.in_process_worker_batch_size == 5
    assert valid.in_process_worker_shutdown_timeout_seconds == 10.0

    with pytest.raises(ValidationError, match="external AI provider"):
        Settings(
            _env_file=None,
            environment="demo",
            demo_mode=True,
            demo_user_password="portfolio-password",  # type: ignore[arg-type]
            access_token_secret="x" * 32,
            cookie_secure=True,
            cookie_samesite="none",
            cors_origins=["https://app.incidentloom.example"],
            demo_allow_ai_generation=True,
            ai_provider="deterministic",
        )
