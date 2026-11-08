"""A replay compared with the run it replays, as one HTML page.

Only lines the judge scored in BOTH runs are compared; the rest are "not checked",
never "fixed". Shares its layout, wording and escaping with report.py.
"""

from collections import defaultdict

from qa.judge import Issue
from qa.record import Entry, Run
from qa.report import (
    CRITERIA_UA,
    SEVERITY_UA,
    _esc,
    _header,
    _lang,
    _list,
    _page,
    _pair,
    _scenario,
    _stopped_note,
    _technical,
    _where,
    findings,
)


def render_replay(before: Run, after: Run) -> str:
    """Line by line against the recorded verdicts: fixed, still there, and new.

    Only lines the judge scored in BOTH runs are compared. A line with no new verdict —
    the judge failed, or skipped it — is "not checked", never "fixed": an API error
    must not read as a translation that got better. Totals are counted the way the
    ordinary report counts them, over those same lines; the fixed / remaining / new
    lists pair issues by line and criterion."""
    old_entries = {entry.key: entry for entry in before.entries}
    lines_of = {entry.key: entry for entry in after.entries}
    both = old_entries.keys() & lines_of.keys()
    comparable = {
        (key, number)
        for key in both
        for number in _scored(old_entries[key]) & _scored(lines_of[key])
    }
    recorded = _serious_by_line(before)
    old = {spot: issues for spot, issues in recorded.items() if spot in comparable}
    now = {spot: issues for spot, issues in _serious_by_line(after).items() if spot in comparable}
    fixed, remaining, new = [], [], []
    for spot in sorted(set(old) | set(now)):
        for criterion in sorted(set(old.get(spot, {})) | set(now.get(spot, {}))):
            was, became = old.get(spot, {}).get(criterion), now.get(spot, {}).get(criterion)
            row = (spot, criterion, was, became)
            (new if was is None else fixed if became is None else remaining).append(row)
    unchecked = [
        _unchecked(lines_of[key], number, criterion, issue)
        for (key, number), issues in sorted(recorded.items())
        if key in both and (key, number) not in comparable
        for criterion, issue in sorted(issues.items())
    ]

    def count(severity: str, run: Run) -> int:
        return sum(
            1
            for f in findings(run)
            if f.issue.severity == severity and (f.entry.key, f.number) in comparable
        )

    summary = (
        f"<p class=lead>Критичних було {count('critical', before)}, "
        f"стало {count('critical', after)}; помітних було {count('notable', before)}, "
        f"стало {count('notable', after)}. Виправлено: {len(fixed)}. "
        f"Лишилось: {len(remaining)}. <strong>Нових: {len(new)}</strong>.</p>"
        "<p class=meta>Порівнюються лише репліки, які суддя оцінив в обох прогонах; "
        "списки нижче зіставляють проблеми за реплікою й критерієм.</p>"
    )
    if unchecked:
        summary += (
            f"<p class=warning>Не перевірено: {len(unchecked)} — суддя не дав нового "
            "вердикту. Вони не рахуються ні виправленими, ні такими, що лишились.</p>"
        )
    vanished = [
        f"{_pair(old_entries[key])} · {_scenario(old_entries[key])} ({key})"
        for key in sorted(old_entries.keys() - lines_of.keys())
    ]
    sections = [
        _header(after, replay=True),
        _stopped_note(after),
        summary,
        "<h2>Нові проблеми</h2>",
        _replay_rows(new, lines_of, before) or "<p>Немає.</p>",
        "<h2>Лишились</h2>",
        _replay_rows(remaining, lines_of, before) or "<p>Немає.</p>",
        "<h2>Виправлено</h2>",
        _replay_rows(fixed, lines_of, before) or "<p>Немає.</p>",
        _list("Не перевірено", unchecked),
        _technical(after),
        _list("Розмови з набору, яких немає в цьому прогоні", vanished),
    ]
    return _page(f"Повторна перевірка: {_lang(after.focus)}", "".join(sections))


def _scored(entry: Entry) -> set[int]:
    return {lv.line for lv in entry.judged.verdict.lines} if entry.judged else set()


def _unchecked(entry: Entry, number: int, criterion: str, issue: Issue) -> str:
    reason = (
        f"суддя не відповів — {entry.judge_error}"
        if entry.judge_error or not entry.judged
        else "суддя не оцінив цю репліку"
    )
    return (
        f"{_where(entry, number)} · {CRITERIA_UA[criterion]} · "
        f"було: {SEVERITY_UA[issue.severity]} — {reason}"
    )


def _serious_by_line(run: Run) -> dict[tuple[str, int], dict[str, Issue]]:
    table: dict[tuple[str, int], dict[str, Issue]] = defaultdict(dict)
    for f in findings(run):
        if f.issue.severity != "minor":
            table[(f.entry.key, f.number)].setdefault(f.issue.criterion, f.issue)
    return table


def _replay_rows(rows, lines_of: dict[str, Entry], before: Run) -> str:
    old_lines = {entry.key: entry for entry in before.entries}
    out = []
    for (key, number), criterion, was, became in rows:
        line = lines_of[key].conversation.lines[number - 1]
        earlier = old_lines.get(key)
        old_translation = earlier.conversation.lines[number - 1].as_read() if earlier else ""
        issue = became or was
        out.append(
            f"<article class='card {_esc(issue.severity)}'>"
            f"<p class=meta>{_esc(_where(lines_of[key], number))} · "
            f"{_esc(CRITERIA_UA[criterion])}"
            f"{' · було: ' + _esc(SEVERITY_UA[was.severity]) if was else ''}"
            f"{' · стало: ' + _esc(SEVERITY_UA[became.severity]) if became else ''}</p>"
            f"<p class=label>Оригінал</p><p class=text>{_esc(line.original)}</p>"
            f"<p class=label>Було</p><p class=text>{_esc(old_translation)}</p>"
            f"<p class=label>Стало</p><p class=text>{_esc(line.as_read())}</p>"
            f"<p>{_esc(issue.explanation)}</p></article>"
        )
    return "".join(out)
