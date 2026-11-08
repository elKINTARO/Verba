"""A run as one self-contained HTML page, in Ukrainian, for the client and the developer.

Every text on the page went through html.escape: the bots' lines and the judge's
words are model output, and a report that renders them raw would run whatever markup
a bot happened to write. No JavaScript, no external files — it opens from disk and
travels as an attachment.

A line's score is capped by its worst issue (a critical issue cannot sit on a 5),
so a judge that contradicts itself cannot lift an average.
"""

import html
import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from app.services.translation.pricing import TOKENS_PER_PRICE_UNIT, cost_usd
from qa.conversation import Line
from qa.judge import Issue, LineVerdict
from qa.record import Entry, Run

SCORE_CAP = {"critical": 2, "notable": 4, "minor": 5}
SEVERITY_ORDER = {"critical": 0, "notable": 1, "minor": 2}
SEVERITY_UA = {"critical": "критична", "notable": "помітна", "minor": "дрібна"}
CRITERIA_UA = {
    "meaning": "зміст",
    "slang": "сленг і ідіоми",
    "style": "стиль",
    "naturalness": "природність",
    "gender": "рід",
    "misunderstanding": "непорозуміння",
}
LANGUAGES_UA = {
    "uk": "українська",
    "fr": "французька",
    "en": "англійська",
    "es": "іспанська",
    "de": "німецька",
    "pl": "польська",
    "ru": "російська",
    "it": "італійська",
    "nl": "нідерландська",
    "tr": "турецька",
    "ro": "румунська",
    "ar": "арабська",
}
SCENARIOS_UA = {
    "rent": "оренда",
    "doctor": "лікар",
    "interview": "співбесіда",
    "paperwork": "документи",
    "neighbours": "сусіди",
    "friends": "друзі",
    "deadline": "дедлайн",
    "delivery": "доставка",
}


@dataclass(frozen=True)
class Finding:
    entry: Entry
    number: int
    line: Line
    issue: Issue


def effective_score(line_verdict: LineVerdict) -> int:
    return min([line_verdict.score] + [SCORE_CAP[i.severity] for i in line_verdict.issues])


def findings(run: Run) -> list[Finding]:
    """Every confirmed issue, worst first."""
    found = [
        Finding(entry, lv.line, entry.conversation.lines[lv.line - 1], issue)
        for entry in run.entries
        if entry.judged
        for lv in entry.judged.verdict.lines
        for issue in lv.issues
    ]
    return sorted(found, key=lambda f: (SEVERITY_ORDER[f.issue.severity], f.entry.key, f.number))


def most_important(found: list[Finding], count: int = 3) -> list[Finding]:
    """The summary's few findings: worst severity first, and within a severity as many
    different language pairs and criteria as there are — three notes on one
    conversation's "tu" and "vous" tell the client one thing, not three."""
    chosen: list[Finding] = []

    def new_pair_and_criterion(f: Finding) -> bool:
        return all(_pair(c.entry) != _pair(f.entry) for c in chosen) and all(
            c.issue.criterion != f.issue.criterion for c in chosen
        )

    def new_pair_or_criterion(f: Finding) -> bool:
        return all(
            (_pair(c.entry), c.issue.criterion) != (_pair(f.entry), f.issue.criterion)
            for c in chosen
        )

    for severity in ("critical", "notable"):
        group = [f for f in found if f.issue.severity == severity]
        for fresh in (new_pair_and_criterion, new_pair_or_criterion, lambda f: True):
            for f in group:
                if len(chosen) == count:
                    return chosen
                if all(f is not c for c in chosen) and fresh(f):
                    chosen.append(f)
    return chosen


def costs(run: Run) -> dict[str, tuple[float, int]]:
    """{part: (dollars, tokens nobody priced)} for bots, translation and judge."""
    spent: dict[str, list] = {"боти": [0.0, 0], "переклад": [0.0, 0], "суддя": [0.0, 0]}

    def add(part: str, model: str | None, tokens_in: int, tokens_out: int) -> None:
        if not (tokens_in or tokens_out):
            return
        if model in run.prices:
            per_in, per_out = run.prices[model]
            price = (tokens_in * per_in + tokens_out * per_out) / TOKENS_PER_PRICE_UNIT
        else:
            price = cost_usd(model, tokens_in, tokens_out) if model else None
        if price is None:
            spent[part][1] += tokens_in + tokens_out
        else:
            spent[part][0] += price

    for entry in run.entries:
        conversation = entry.conversation
        for line in conversation.lines:
            add("боти", run.bot_model, line.bot_input_tokens, line.bot_output_tokens)
            add("переклад", line.model, line.input_tokens, line.output_tokens)
        add(
            "боти",
            run.bot_model,
            conversation.failed_bot_input_tokens,
            conversation.failed_bot_output_tokens,
        )
        if entry.judged:
            add("суддя", entry.judged.model, entry.judged.input_tokens, entry.judged.output_tokens)
        add(
            "суддя",
            run.judge_model,
            entry.failed_judge_input_tokens,
            entry.failed_judge_output_tokens,
        )
    return {part: (round(usd, 4), unpriced) for part, (usd, unpriced) in spent.items()}


def render(run: Run) -> str:
    found = findings(run)
    serious = [f for f in found if f.issue.severity != "minor"]
    body = [
        _header(run),
        _summary(run, found),
        _pairs_table(run, found),
        _criteria_table(found),
        "<h2>Знахідки</h2>",
        "".join(_finding_card(f) for f in serious) or "<p>Критичних і помітних немає.</p>",
        "<h2>Усі розмови</h2>",
        "".join(_conversation(entry) for entry in run.entries),
        _technical(run),
    ]
    return _page(f"Перевірка перекладу: {_lang(run.focus)}", "".join(body))


def _header(run: Run, *, replay: bool = False) -> str:
    kind = "Повторна перевірка" if replay else "Перевірка перекладу"
    warning = (
        f"<p class='warning'>Прогін зроблено з TRANSLATION_FORCE_TIER={_esc(run.force_tier)}: "
        "модель обиралась не так, як у застосунку. Цифри не відповідають продакшну.</p>"
        if run.force_tier
        else ""
    )
    return (
        f"<h1>{kind}: {_esc(_lang(run.focus))}</h1>"
        f"<p class=meta>{run.started_at:%d.%m.%Y %H:%M} · номер прогону {run.seed}</p>{warning}"
    )


def _summary(run: Run, found: list[Finding]) -> str:
    judged = [e for e in run.entries if e.judged]
    unfinished = [e for e in run.entries if not e.conversation.finished]
    lines = sum(len(e.conversation.lines) for e in judged)
    scores = _scores(judged)
    severity = Counter(f.issue.severity for f in found)
    top = most_important(found)
    parts = [
        f"<p class=lead>Боти провели {_n(len(run.entries), CONVERSATIONS)}: "
        f"{_esc(_lang(run.focus))} з {_n(len({_other(e) for e in run.entries}), LANGUAGES)}. "
        f"Оцінено {_n(len(judged), CONVERSATIONS)}, {_n(lines, LINES)}. "
        f"Середня оцінка перекладу — <strong>{_avg(scores)}</strong> з 5. "
        f"Критичних помилок: {severity['critical']}, помітних: {severity['notable']}, "
        f"дрібних: {severity['minor']}.</p>"
    ]
    parts.append(_stopped_note(run))
    if unfinished:
        parts.append(
            f"<p>Не завершились через збій бота й не оцінювались: "
            f"{_n(len(unfinished), CONVERSATIONS)} "
            "(причини в технічному блоці).</p>"
        )
    if top:
        parts.append("<p>Найважливіше:</p><ol>")
        parts += [
            f"<li><strong>{_esc(_pair(f.entry))}</strong>: {_esc(f.issue.explanation)}</li>"
            for f in top
        ]
        parts.append("</ol>")
    return "<section class=summary>" + "".join(parts) + "</section>"


def _pairs_table(run: Run, found: list[Finding]) -> str:
    by_pair: dict[str, list[Entry]] = defaultdict(list)
    for entry in run.entries:
        by_pair[_pair(entry)].append(entry)
    rows = []
    for pair, entries in sorted(by_pair.items()):
        judged = [e for e in entries if e.judged]
        mine = [f for f in found if _pair(f.entry) == pair]
        severity = Counter(f.issue.severity for f in mine)
        not_translated = sum(
            1
            for e in judged
            for line in e.conversation.lines
            if line.same_language or line.untranslated or line.translation_error
        )
        misunderstood = sum(1 for f in mine if f.issue.criterion == "misunderstanding")
        rows.append(
            f"<tr><th>{_esc(pair)}</th><td>{len(judged)} з {len(entries)}</td>"
            f"<td>{_avg(_scores(judged))}</td><td>{severity['critical']}</td>"
            f"<td>{severity['notable']}</td><td>{severity['minor']}</td>"
            f"<td>{not_translated}</td><td>{misunderstood}</td></tr>"
        )
    return (
        "<h2>По мовних парах</h2><div class=scroll><table><thead><tr><th>Пара</th>"
        "<th>Розмов оцінено</th><th>Оцінка</th><th>Критичні</th><th>Помітні</th>"
        "<th>Дрібні</th><th>Без перекладу</th><th>Непорозуміння</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table></div>"
    )


def _criteria_table(found: list[Finding]) -> str:
    counts: dict[str, Counter] = defaultdict(Counter)
    for f in found:
        counts[f.issue.criterion][f.issue.severity] += 1
    rows = "".join(
        f"<tr><th>{_esc(CRITERIA_UA[c])}</th><td>{counts[c]['critical']}</td>"
        f"<td>{counts[c]['notable']}</td><td>{counts[c]['minor']}</td></tr>"
        for c in sorted(counts, key=lambda c: -sum(counts[c].values()))
    )
    return (
        "<h2>Де помиляється переклад</h2><div class=scroll><table><thead><tr>"
        "<th>Критерій</th><th>Критичні</th><th>Помітні</th><th>Дрібні</th></tr></thead>"
        f"<tbody>{rows or '<tr><td colspan=4>Проблем не знайдено.</td></tr>'}</tbody>"
        "</table></div>"
    )


def _finding_card(f: Finding) -> str:
    lines = f.entry.conversation.lines
    context = "".join(
        f"<p class=context>{_esc(_speaker(f.entry, earlier))}: "
        f"{_esc(_shortened(earlier.as_read()))}</p>"
        for earlier in lines[max(0, f.number - 3) : f.number - 1]
    )
    return (
        f"<article class='card {_esc(f.issue.severity)}'>"
        f"<p class=meta>{_esc(_where(f.entry, f.number))} · "
        f"{_esc(SEVERITY_UA[f.issue.severity])} · {_esc(CRITERIA_UA[f.issue.criterion])}</p>"
        f"{context}"
        f"<p class=label>Оригінал</p><p class=text>{_esc(f.line.original)}</p>"
        f"<p class=label>Переклад</p><p class=text>{_marked(f.line.as_read(), f.issue.quote)}</p>"
        f"<p>Суддя вважає: {_esc(f.issue.explanation)}</p>"
        f"<p class=better>Краще: {_esc(f.issue.better)}</p></article>"
    )


def _conversation(entry: Entry) -> str:
    conversation = entry.conversation
    verdicts = (
        {lv.line: lv for lv in entry.judged.verdict.lines} if entry.judged else {}
    )
    score = _avg(_scores([entry])) if entry.judged else "не оцінено"
    rows = []
    for number, line in enumerate(conversation.lines, start=1):
        lv = verdicts.get(number)
        flags = _flags(line)
        issues = "".join(
            f"<li class={_esc(i.severity)}>{_esc(SEVERITY_UA[i.severity])}, "
            f"{_esc(CRITERIA_UA[i.criterion])}: {_esc(i.explanation)}</li>"
            for i in (lv.issues if lv else [])
        )
        rows.append(
            f"<tr><td>{number}</td><td>{_esc(_speaker(entry, line))}</td>"
            f"<td class=text>{_esc(line.original)}</td>"
            f"<td class=text>{flags}{_esc(line.as_read())}"
            f"{'<ul>' + issues + '</ul>' if issues else ''}</td>"
            f"<td>{effective_score(lv) if lv else '—'}</td></tr>"
        )
    setup = conversation.setup
    personas = "".join(
        f"<li>{side}: {_esc(_lang(p.lang))}, {_esc(p.manner.split(':')[0])}, "
        f"стиль «{_esc(p.style)}»</li>"
        for side, p in (("A", setup.a), ("B", setup.b))
    )
    summary = f"<p>{_esc(entry.judged.verdict.summary)}</p>" if entry.judged else ""
    return (
        f"<details><summary>{_esc(_pair(entry))} · {_esc(_scenario(entry))} · "
        f"{_n(len(conversation.lines), LINES)} · оцінка {score}</summary>"
        f"<ul class=personas>{personas}</ul>{summary}<div class=scroll><table class=lines>"
        "<thead><tr><th>#</th><th>Хто</th><th>Оригінал</th><th>Що побачив читач</th>"
        f"<th>Оцінка</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div></details>"
    )


def _technical(run: Run) -> str:
    spent = costs(run)
    cost_rows = "".join(
        f"<tr><th>{_esc(part)}</th><td>${usd:.2f}</td>"
        f"<td>{f'{unpriced} токенів без ціни' if unpriced else ''}</td></tr>"
        for part, (usd, unpriced) in spent.items()
    )
    total = sum(usd for usd, _ in spent.values())
    problems = []
    for entry in run.entries:
        where = f"{_pair(entry)} · {_scenario(entry)}"
        if entry.conversation.ended_by == "crashed":
            problems.append(f"{where}: розмова зламалась — {entry.conversation.error}")
        elif entry.conversation.error:
            problems.append(f"{where}: бот не відповів — {entry.conversation.error}")
        if entry.judge_error:
            problems.append(f"{where}: суддя не відповів — {entry.judge_error}")
        if entry.judged and entry.judged.unscored:
            numbers = ", ".join(map(str, entry.judged.unscored))
            problems.append(f"{where}: суддя не оцінив репліки {numbers}")
    unconfirmed = [
        f"{_where(entry, u.line)} · {CRITERIA_UA[u.issue.criterion]} ({u.reason}): "
        f"«{u.issue.quote}» — {u.issue.explanation}"
        for entry in run.entries
        if entry.judged
        for u in entry.judged.unconfirmed
    ]
    cheap, strong = run.translation_models
    return (
        "<section class=technical><h2>Технічний блок</h2>"
        f"<p>Боти: {_esc(run.bot_model)}. Переклад: {_esc(cheap)} / {_esc(strong)}"
        f"{' (примусово ' + _esc(run.force_tier) + ')' if run.force_tier else ''}. "
        f"Суддя: {_esc(run.judge_model)}. Номер прогону: {run.seed}.</p>"
        f"<table><tbody>{cost_rows}<tr><th>Разом</th><td>${total:.2f}</td><td></td></tr>"
        "</tbody></table>"
        + _list("Збої", problems)
        + _list("Суддя вважав, але цитати не знайшлося", unconfirmed)
        + "</section>"
    )


STOP_UA = {
    "budget": "вичерпано ліміт витрат",
    "failures": "кілька розмов поспіль впали — причина в технічному блоці",
    "interrupted": "прогін перервано вручну",
}


def _stopped_note(run: Run) -> str:
    """A run cut short must say so: "23 conversations" alone reads as a full run."""
    if not run.stopped:
        return ""
    missing = max(run.planned - len(run.entries), 0)
    return (
        f"<p class=warning>Прогін зупинено достроково: {_esc(STOP_UA[run.stopped])}. "
        f"Не почались: {_n(missing, CONVERSATIONS)} з {run.planned}. Висновки — лише "
        "щодо розмов, які відбулися.</p>"
    )


def _list(title: str, items: list[str]) -> str:
    if not items:
        return ""
    return f"<h3>{_esc(title)}</h3><ul>" + "".join(f"<li>{_esc(i)}</li>" for i in items) + "</ul>"


def _flags(line: Line) -> str:
    if line.same_language:
        return "<span class=flag>не перекладено: прочитано як мову читача</span> "
    if line.translation_error:
        return "<span class=flag>переклад упав, показано оригінал</span> "
    if line.untranslated:
        return "<span class=flag>застосунок віддав оригінал</span> "
    return ""


def _marked(text: str, quote: str) -> str:
    words = quote.split()
    match = re.search(r"\s+".join(map(re.escape, words)), text, re.IGNORECASE) if words else None
    if not match:
        return _esc(text)
    start, end = match.span()
    return f"{_esc(text[:start])}<mark>{_esc(text[start:end])}</mark>{_esc(text[end:])}"


CONVERSATIONS = ("розмова", "розмови", "розмов")
LINES = ("репліка", "репліки", "реплік")
LANGUAGES = ("мовою", "мовами", "мовами")
_CONTEXT_CHARS = 160


def _n(count: int, forms: tuple[str, str, str]) -> str:
    """Ukrainian agreement: 1 розмова, 2 розмови, 5 розмов, 11 розмов, 21 розмова."""
    if count % 10 == 1 and count % 100 != 11:
        form = forms[0]
    elif 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        form = forms[1]
    else:
        form = forms[2]
    return f"{count} {form}"


def _shortened(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _CONTEXT_CHARS else flat[: _CONTEXT_CHARS - 1].rstrip() + "…"


def _scores(entries: list[Entry]) -> list[int]:
    return [
        effective_score(lv) for e in entries if e.judged for lv in e.judged.verdict.lines
    ]


def _avg(scores: list[int]) -> str:
    return f"{sum(scores) / len(scores):.1f}" if scores else "—"


def _lang(code: str) -> str:
    return LANGUAGES_UA.get(code, code)


def _other(entry: Entry) -> str:
    return entry.conversation.setup.b.lang


def _pair(entry: Entry) -> str:
    setup = entry.conversation.setup
    return f"{setup.a.lang} ↔ {setup.b.lang}"


def _scenario(entry: Entry) -> str:
    key = entry.conversation.setup.scenario
    return SCENARIOS_UA.get(key, key)


def _speaker(entry: Entry, line: Line) -> str:
    persona = entry.conversation.setup.a if line.side == "a" else entry.conversation.setup.b
    return f"{line.side.upper()} ({persona.lang})"


def _where(entry: Entry, number: int) -> str:
    line = entry.conversation.lines[number - 1] if number <= len(entry.conversation.lines) else None
    direction = f"{line.source_lang} → {line.target_lang}" if line else _pair(entry)
    return f"{direction} · {_scenario(entry)} · репліка {number}"


def _esc(text: object) -> str:
    return html.escape(str(text), quote=True)


_CSS = """
:root{--bg:#f7f7f5;--card:#fff;--text:#1d1d1b;--muted:#6b6b66;--line:#e2e2dc;
--critical:#c62828;--notable:#b26a00;--minor:#7a7a74;--mark:#ffe08a;--warn:#fff3cd}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--card:#20201e;--text:#ecece8;
--muted:#a3a39c;--line:#34342f;--critical:#ef6b6b;--notable:#f0a54a;--minor:#9a9a93;
--mark:#6b5513;--warn:#4a3d12}}
*{box-sizing:border-box}
body{margin:0 auto;max-width:1100px;padding:24px 16px 64px;background:var(--bg);
color:var(--text);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
h1{font-size:26px;margin:0 0 4px}h2{margin-top:40px;font-size:20px}
.meta,.label,.context{color:var(--muted);font-size:13px;margin:4px 0}
.lead{font-size:17px}.summary{background:var(--card);border:1px solid var(--line);
border-radius:12px;padding:16px 20px}
.warning{background:var(--warn);padding:10px 14px;border-radius:8px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;background:var(--card)}
th,td{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
.card{background:var(--card);border:1px solid var(--line);border-left:4px solid var(--minor);
border-radius:10px;padding:12px 16px;margin:12px 0}
.card.critical{border-left-color:var(--critical)}.card.notable{border-left-color:var(--notable)}
.text{white-space:pre-wrap;margin:2px 0 8px}.better{color:var(--muted)}
mark{background:var(--mark);color:inherit;border-radius:3px;padding:0 2px}
details{background:var(--card);border:1px solid var(--line);border-radius:10px;
margin:8px 0;padding:8px 14px}summary{cursor:pointer;font-weight:600}
li.critical{color:var(--critical)}li.notable{color:var(--notable)}li.minor{color:var(--minor)}
.flag{display:inline-block;font-size:12px;color:var(--critical);margin-bottom:4px}
.technical{color:var(--muted);font-size:14px}
"""


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang=uk><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{_esc(title)}</title><style>{_CSS}</style></head>"
        f"<body>{body}</body></html>"
    )
