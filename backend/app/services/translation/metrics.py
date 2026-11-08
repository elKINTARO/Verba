import asyncio
import logging
from dataclasses import dataclass, field

from app.services.translation.base import TranslationResult

logger = logging.getLogger("verba.translation.metrics")

SUMMARY_INTERVAL_SECONDS = 60

_MAX_SAMPLES = 10_000


@dataclass
class _Window:
    ok: int = 0
    failed: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    prompt_cache_read_tokens: int = 0
    prompt_cache_write_tokens: int = 0
    latencies_ms: list[float] = field(default_factory=list)


KINDS = ("message", "document")

_windows: dict[str, _Window] = {kind: _Window() for kind in KINDS}


def record(
    target_lang: str,
    tier: str,
    result: TranslationResult | None,
    latency_ms: float,
    kind: str = "message",
) -> None:
    """One translation finished. `result is None` means it failed.

    Counted per kind rather than into one pile. A chat message is answered in seconds
    and a document batch takes as long as it takes, so folding them together moves the
    p95 to somewhere no message ever was and nothing is left that says whether chat is
    healthy. The two are separate questions and get separate lines.
    """
    window = _windows[kind]
    if result is None:
        logger.info(
            "translation kind=%s target=%s tier=%s outcome=failed latency_ms=%d",
            kind,
            target_lang,
            tier,
            latency_ms,
        )
        window.failed += 1
        return

    logger.info(
        "translation kind=%s target=%s tier=%s provider=%s model=%s cached=%s "
        "in_tokens=%d out_tokens=%d latency_ms=%d",
        kind,
        target_lang,
        tier,
        result.provider,
        result.model,
        str(result.cached).lower(),
        result.input_tokens,
        result.output_tokens,
        latency_ms,
    )
    window.ok += 1
    window.cache_hits += int(result.cached)
    window.input_tokens += result.input_tokens
    window.output_tokens += result.output_tokens
    window.prompt_cache_read_tokens += result.cache_read_tokens
    window.prompt_cache_write_tokens += result.cache_write_tokens
    if len(window.latencies_ms) < _MAX_SAMPLES:
        window.latencies_ms.append(latency_ms)


def _percentile(ordered: list[float], fraction: float) -> float:
    """Nearest-rank on an already-sorted list. Empty is the caller's problem."""
    index = min(len(ordered) - 1, int(len(ordered) * fraction))
    return ordered[index]


def emit_summary() -> None:
    """Log each kind's window and start new ones. Silent about a kind with no work."""
    for kind in KINDS:
        window = _windows[kind]
        _windows[kind] = _Window()
        total = window.ok + window.failed
        if total == 0:
            continue

        ordered = sorted(window.latencies_ms)
        p50 = _percentile(ordered, 0.50) if ordered else 0.0
        p95 = _percentile(ordered, 0.95) if ordered else 0.0
        logger.info(
            "translation_summary kind=%s window_s=%d translations=%d failed=%d "
            "cache_hit_rate=%.2f p50_ms=%d p95_ms=%d in_tokens=%d out_tokens=%d "
            "prompt_cache_read=%d prompt_cache_write=%d",
            kind,
            SUMMARY_INTERVAL_SECONDS,
            total,
            window.failed,
            (window.cache_hits / window.ok) if window.ok else 0.0,
            p50,
            p95,
            window.input_tokens,
            window.output_tokens,
            window.prompt_cache_read_tokens,
            window.prompt_cache_write_tokens,
        )


async def run_summary_loop() -> None:
    while True:
        await asyncio.sleep(SUMMARY_INTERVAL_SECONDS)
        emit_summary()
