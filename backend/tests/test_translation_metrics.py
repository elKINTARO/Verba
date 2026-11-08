import logging

import pytest

from app.services.translation import metrics
from app.services.translation.base import TranslationResult


@pytest.fixture(autouse=True)
def clean_window():
    metrics.emit_summary()
    yield
    metrics.emit_summary()


def _result(cached=False, inp=10, out=5, read=0, written=0):
    return TranslationResult(
        text="ignored",
        provider="claude",
        model="claude-haiku-4-5",
        input_tokens=inp,
        output_tokens=out,
        cached=cached,
        cache_read_tokens=read,
        cache_write_tokens=written,
    )


def _lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "verba.translation.metrics"]


def test_each_translation_logs_latency_tokens_and_cache_state(caplog):
    with caplog.at_level(logging.INFO):
        metrics.record("fr", "cheap", _result(cached=True, inp=42, out=17), 1234.5)

    line = _lines(caplog)[0]
    assert "target=fr" in line
    assert "tier=cheap" in line
    assert "model=claude-haiku-4-5" in line
    assert "cached=true" in line
    assert "in_tokens=42" in line
    assert "out_tokens=17" in line
    assert "latency_ms=1234" in line


def test_failures_are_logged_as_failed(caplog):
    with caplog.at_level(logging.INFO):
        metrics.record("de", "strong", None, 900.0)

    line = _lines(caplog)[0]
    assert "outcome=failed" in line
    assert "target=de" in line


def test_summary_reports_cache_hit_rate_and_percentiles(caplog):
    for i in range(100):
        metrics.record("fr", "cheap", _result(cached=i < 30), float(i))

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    summary = next(line for line in _lines(caplog) if line.startswith("translation_summary"))
    assert "translations=100" in summary
    assert "cache_hit_rate=0.30" in summary
    assert "p50_ms=50" in summary
    assert "p95_ms=95" in summary
    assert "in_tokens=1000" in summary
    assert "out_tokens=500" in summary


def test_failures_do_not_inflate_the_cache_hit_rate(caplog):
    metrics.record("fr", "cheap", _result(cached=True), 10.0)
    metrics.record("fr", "cheap", None, 10.0)

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    summary = next(line for line in _lines(caplog) if line.startswith("translation_summary"))
    assert "translations=2" in summary
    assert "failed=1" in summary
    assert "cache_hit_rate=1.00" in summary


def test_summary_is_silent_when_nothing_happened(caplog):
    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    assert not [line for line in _lines(caplog) if line.startswith("translation_summary")]


def test_summary_starts_a_new_window(caplog):
    metrics.record("fr", "cheap", _result(), 10.0)
    metrics.emit_summary()

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    assert not [line for line in _lines(caplog) if line.startswith("translation_summary")]


def test_sample_list_is_bounded(caplog):
    for _ in range(metrics._MAX_SAMPLES + 50):
        metrics.record("fr", "cheap", _result(), 5.0)

    assert len(metrics._windows["message"].latencies_ms) == metrics._MAX_SAMPLES

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    summary = next(line for line in _lines(caplog) if line.startswith("translation_summary"))
    assert f"translations={metrics._MAX_SAMPLES + 50}" in summary


def test_the_summary_shows_whether_the_providers_prompt_cache_ever_engaged(caplog):
    metrics.record("fr", "cheap", _result(inp=1050, read=900, written=50), 5.0)
    metrics.record("de", "cheap", _result(inp=340), 5.0)

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    summary = next(line for line in _lines(caplog) if line.startswith("translation_summary"))
    assert "prompt_cache_read=900" in summary
    assert "prompt_cache_write=50" in summary


def test_the_providers_prompt_cache_is_not_confused_with_our_redis_one(caplog):
    metrics.record("fr", "cheap", _result(cached=True), 5.0)
    metrics.record("de", "cheap", _result(inp=1050, read=1000), 5.0)

    with caplog.at_level(logging.INFO):
        metrics.emit_summary()

    summary = next(line for line in _lines(caplog) if line.startswith("translation_summary"))
    assert "cache_hit_rate=0.50" in summary
    assert "prompt_cache_read=1000" in summary
