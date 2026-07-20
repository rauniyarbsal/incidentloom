from signalops.infrastructure.logging import redact_sensitive


def test_structured_log_redaction_preserves_metrics() -> None:
    event = redact_sensitive(
        object(),
        "info",
        {
            "access_token": "secret-value",
            "content": "incident evidence",
            "input_token_count": 42,
            "duration_ms": 8.5,
        },
    )

    assert event["access_token"] == "[redacted]"
    assert event["content"] == "[redacted]"
    assert event["input_token_count"] == 42
