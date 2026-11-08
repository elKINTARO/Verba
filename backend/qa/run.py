"""`make qa-bots lang=fr` and `make qa-replay lang=fr`.

bots    55 live conversations (the focus language with each of the other eleven,
        five per pair), each judged; conversations with a critical or notable finding are
        copied into regression/ for the developer to review before committing.
replay  every conversation in regression/ that involves the language, re-translated
        from its recorded originals and judged again, compared with its old verdict.

Before anything is spent the run checks its setup, refuses a model with no price
(its tokens would escape the budget), prints an estimate and asks. The budget is
checked before each conversation starts; conversations already running finish.
"""

import argparse
import asyncio
import datetime as dt
import sys
from collections.abc import Callable
from pathlib import Path

from app.core.config import settings
from app.services.translation.pricing import MODEL_PRICES
from qa.conversation import Conversation, context_for, run_conversation, translate_line
from qa.judge import JudgeError, judge
from qa.record import Entry, Run
from qa.replay_report import render_replay
from qa.report import costs, render
from qa.scenarios import LANGUAGES, Setup, plan_pair

HERE = Path(__file__).parent
RUNS = HERE / "runs"
REGRESSION = HERE / "regression"

CONCURRENT_CONVERSATIONS = 5
STOP_AFTER_FAILURES = 5
"""The first this many conversations all failing means a cause none of the rest will
escape — a rejected parameter, an empty balance — so the run stops and says why."""

ESTIMATE_PER_CONVERSATION = {"bots": 0.22, "replay": 0.15}
"""$ measured on 2026-09-30/10-01: bots ≈ $0.05, translation ≈ $0.08, judge ≈ $0.085."""


def api_key() -> str:
    """The testers' own key when there is one, so a run neither shares the app's rate
    limits nor hides inside its bill; the app's key otherwise."""
    return settings.qa_anthropic_api_key or settings.anthropic_api_key


def models() -> dict[str, str]:
    return {
        "bot": settings.qa_bot_model,
        "judge": settings.qa_judge_model,
        "cheap": settings.claude_model_cheap,
        "strong": settings.claude_model_strong,
    }


def check_setup(used: dict[str, str]) -> list[str]:
    """Problems that must stop a run before it spends anything."""
    problems = []
    if settings.translation_provider != "claude":
        problems.append(
            f"TRANSLATION_PROVIDER is {settings.translation_provider!r}; the testers check "
            "the real translation, so it must be 'claude'"
        )
    if not api_key():
        problems.append("neither QA_ANTHROPIC_API_KEY nor ANTHROPIC_API_KEY is set")
    for role, model in used.items():
        if model not in MODEL_PRICES:
            problems.append(
                f"{model} ({role}) has no price in pricing.MODEL_PRICES, so the budget "
                "could not see what it costs"
            )
    return problems


class Ledger:
    """The run being written, and whether another conversation may start. Why it stopped
    early, if it did, goes into the run itself, so the report can say so."""

    def __init__(self, run: Run, budget: float):
        self.run = run
        self.budget = budget

    @property
    def spent(self) -> float:
        return sum(usd for usd, _ in costs(self.run).values())

    def may_start(self) -> bool:
        if self.run.stopped is None and self.spent >= self.budget:
            self.run.stopped = "budget"
            self.run.stop_detail = f"${self.budget:.2f}"
        return self.run.stopped is None

    def add(self, entry: Entry) -> None:
        """Five failures in a row stop the run wherever they come, not only at the start:
        a balance that runs dry halfway made 44 conversations knock on a closed account. A failure between finished ones is a bad conversation;
        five in a row is the setup."""
        self.run.entries.append(entry)
        last = self.run.entries[-STOP_AFTER_FAILURES:]
        if (
            self.run.stopped is None
            and len(last) == STOP_AFTER_FAILURES
            and all(not e.conversation.finished for e in last)
        ):
            self.run.stopped = "failures"
            self.run.stop_detail = last[-1].conversation.error


async def judged(entry: Entry, judge_client, judge_model: str, *, replay: bool) -> Entry:
    """An unfinished conversation is not judged, and neither is one with no line in it
    (a bot that ended the talk on its first turn): the judge would be paid for nothing."""
    if not entry.conversation.finished or not entry.conversation.lines:
        return entry
    try:
        entry.judged = await judge(judge_client, judge_model, entry.conversation, replay=replay)
    except JudgeError as exc:
        entry.judge_error = str(exc)
        entry.failed_judge_input_tokens = exc.input_tokens
        entry.failed_judge_output_tokens = exc.output_tokens
    return entry


async def run_all(jobs: list[tuple[str, Setup, Callable]], ledger: Ledger, say=print) -> None:
    """`jobs` are (key, setup, coroutine factory returning an Entry); five at a time.

    A conversation that breaks in a way nothing expected is recorded as "crashed", with
    the error, and the run goes on: one bad conversation must not throw away the forty
    already paid for."""
    gate = asyncio.Semaphore(CONCURRENT_CONVERSATIONS)
    ledger.run.planned = len(jobs)

    async def one(key: str, setup: Setup, make) -> None:
        async with gate:
            if not ledger.may_start():
                return
            try:
                entry = await make()
            except Exception as exc:
                entry = Entry(
                    key=key,
                    conversation=Conversation(
                        setup=setup,
                        ended_by="crashed",
                        error=f"{type(exc).__name__}: {exc}"[:300],
                    ),
                )
            ledger.add(entry)
            say(
                f"[{len(ledger.run.entries)}/{len(jobs)}] {key}: "
                f"{len(entry.conversation.lines)} lines, {entry.conversation.ended_by}"
                f"{', judge failed' if entry.judge_error else ''} — ${ledger.spent:.2f} so far"
            )

    await asyncio.gather(*(one(key, setup, make) for key, setup, make in jobs))
    if ledger.run.stopped:
        say(f"STOPPED: {stop_reason(ledger.run)}")


def stop_reason(run: Run) -> str:
    return {
        "budget": f"the budget of {run.stop_detail} was reached",
        "failures": f"{STOP_AFTER_FAILURES} conversations in a row failed: {run.stop_detail}",
        "interrupted": "interrupted by hand",
    }[run.stopped]


async def bots(
    run: Run,
    *,
    per_pair: int,
    budget: float,
    bot_client,
    judge_client,
    provider,
    used: dict[str, str],
    say=print,
) -> Run:
    """Fills `run` as it goes: the caller holds it, so an interrupted run still has
    every conversation that finished."""
    focus, seed = run.focus, run.seed
    ledger = Ledger(run, budget)
    jobs = []
    for other in LANGUAGES:
        if other == focus:
            continue
        for n, setup in enumerate(plan_pair(focus, other, per_pair, seed), start=1):
            key = f"{seed}-{focus}-{other}-{n}"

            async def make(key=key, setup=setup) -> Entry:
                conversation = await run_conversation(setup, bot_client, used["bot"], provider)
                entry = Entry(key=key, conversation=conversation)
                return await judged(entry, judge_client, used["judge"], replay=False)

            jobs.append((key, setup, make))
    await run_all(jobs, ledger, say)
    return run


async def replay(
    run: Run,
    recorded: list[Entry],
    *,
    budget: float,
    judge_client,
    provider,
    used: dict[str, str],
    say=print,
) -> Run:
    ledger = Ledger(run, budget)

    def job(old: Entry):
        async def make() -> Entry:
            setup = old.conversation.setup
            lines = []
            for line in old.conversation.lines:
                sender, reader = (setup.a, setup.b) if line.side == "a" else (setup.b, setup.a)
                lines.append(
                    await translate_line(
                        provider,
                        side=line.side,
                        text=line.original,
                        sender=sender,
                        reader=reader,
                        context=context_for(lines, line.side),
                    )
                )
            conversation = Conversation(
                setup=setup, lines=lines, ended_by=old.conversation.ended_by
            )
            entry = Entry(key=old.key, conversation=conversation)
            return await judged(entry, judge_client, used["judge"], replay=True)

        return make

    await run_all(
        [(old.key, old.conversation.setup, job(old)) for old in recorded], ledger, say
    )
    return run


def worth_keeping(entry: Entry) -> bool:
    """A critical or notable confirmed finding. Minor ones are not worth a re-run."""
    return bool(entry.judged) and any(
        issue.severity != "minor" for lv in entry.judged.verdict.lines for issue in lv.issues
    )


def recorded_for(focus: str, folder: Path | None = None) -> list[Entry]:
    folder = folder or REGRESSION
    entries = [Entry.model_validate_json(p.read_text()) for p in sorted(folder.glob("*.json"))]
    return [
        e for e in entries if focus in (e.conversation.setup.a.lang, e.conversation.setup.b.lang)
    ]


def save(run: Run, page: str, folder: Path | None = None) -> Path:
    folder = folder or RUNS
    name = f"{run.started_at:%Y-%m-%d-%H%M}-{run.focus}{'-replay' if run.replay else ''}"
    out = folder / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(run.model_dump_json(indent=1))
    (out / "report.html").write_text(page)
    return out


def keep_for_regression(run: Run, folder: Path | None = None) -> int:
    folder = folder or REGRESSION
    folder.mkdir(parents=True, exist_ok=True)
    kept = [e for e in run.entries if worth_keeping(e)]
    for entry in kept:
        (folder / f"{entry.key}.json").write_text(entry.model_dump_json(indent=1))
    return len(kept)


def new_run(focus: str, seed: int, used: dict[str, str], *, replay: bool) -> Run:
    return Run(
        started_at=dt.datetime.now(),
        focus=focus,
        seed=seed,
        replay=replay,
        bot_model=used["bot"],
        judge_model=used["judge"],
        translation_models=(used["cheap"], used["strong"]),
        force_tier=settings.translation_force_tier,
        prices={model: MODEL_PRICES[model] for model in used.values() if model in MODEL_PRICES},
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qa.run", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("bots", "replay"):
        p = sub.add_parser(mode)
        p.add_argument("--lang", required=True, choices=LANGUAGES)
        p.add_argument("--budget", type=float, default=15.0, help="$ cap for the run")
        p.add_argument("--yes", action="store_true", help="skip the confirmation")
        if mode == "bots":
            p.add_argument("--per-pair", type=int, default=5)
            p.add_argument("--seed", type=int, default=int(f"{dt.date.today():%Y%m%d}"))
    args = parser.parse_args(argv)

    used = models()
    problems = check_setup(used)
    if problems:
        print("Cannot run:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 2
    if settings.translation_force_tier:
        print(
            f"WARNING: TRANSLATION_FORCE_TIER={settings.translation_force_tier} — every "
            "translation uses that tier, which is not what the app does. Unset it for a "
            "run whose numbers you will show anyone."
        )

    recorded = recorded_for(args.lang) if args.mode == "replay" else []
    count = len(recorded) if args.mode == "replay" else args.per_pair * (len(LANGUAGES) - 1)
    if count == 0:
        print(f"Nothing to replay: no conversation with {args.lang} in {REGRESSION}.")
        return 0
    estimate = count * ESTIMATE_PER_CONVERSATION[args.mode]
    print(f"{count} conversations, about ${estimate:.2f}; budget ${args.budget:.2f}.")
    if not args.yes and input("Start? [y/N] ").strip().lower() != "y":
        return 1

    import anthropic

    from app.services.translation.providers.claude import ClaudeProvider

    client = anthropic.AsyncAnthropic(api_key=api_key())
    provider = ClaudeProvider(client, used["cheap"], used["strong"])
    replaying = args.mode == "replay"
    run = new_run(args.lang, 0 if replaying else args.seed, used, replay=replaying)
    if replaying:
        work = replay(
            run, recorded, budget=args.budget, judge_client=client, provider=provider, used=used
        )
    else:
        work = bots(
            run,
            per_pair=args.per_pair,
            budget=args.budget,
            bot_client=client,
            judge_client=client,
            provider=provider,
            used=used,
        )
    try:
        asyncio.run(work)
    except KeyboardInterrupt:
        run.stopped = "interrupted"
        print(f"\nInterrupted: saving the {len(run.entries)} conversations that finished.")
    if replaying:
        before = Run(
            started_at=dt.datetime.now(),
            focus=args.lang,
            seed=0,
            bot_model=used["bot"],
            judge_model=used["judge"],
            translation_models=(used["cheap"], used["strong"]),
            entries=recorded,
        )
        out = save(run, render_replay(before, run))
    else:
        out = save(run, render(run))
        print(f"Kept for regression: {keep_for_regression(run)} conversations in {REGRESSION}")
    print(f"Spent ${sum(usd for usd, _ in costs(run).values()):.2f}. Report: {out / 'report.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
