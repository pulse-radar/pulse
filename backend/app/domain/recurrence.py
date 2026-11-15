"""Recurring tasks: a tiny rule language and the next-occurrence calculation.

Rules (stored in tasks.recurrence):
    DAILY               every day
    WEEKDAYS            Monday to Friday
    WEEKLY:0,2          on the given weekdays (0 = Monday ... 6 = Sunday)
    MONTHLY:5           on day 5 of every month (clamped to the month's last day)

When an occurrence is completed the next one is created (one open occurrence per series).
"""

import calendar
import re
from datetime import date, timedelta

WEEKDAY_NAMES = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_RULE_RE = re.compile(r"^(DAILY|WEEKDAYS|WEEKLY:[0-6](?:,[0-6]){0,6}|MONTHLY:(?:[1-9]|[12]\d|3[01]))$")


class InvalidRecurrence(ValueError):
    pass


def normalize_rule(rule: str | None) -> str | None:
    if rule is None:
        return None
    rule = rule.strip().upper()
    if not rule:
        return None
    if not _RULE_RE.match(rule):
        raise InvalidRecurrence("Regra de repetição inválida.")
    if rule.startswith("WEEKLY:"):
        days = sorted({int(d) for d in rule.split(":", 1)[1].split(",")})
        if days == [0, 1, 2, 3, 4]:
            return "WEEKDAYS"
        if len(days) == 7:
            return "DAILY"
        return "WEEKLY:" + ",".join(map(str, days))
    return rule


def _weekdays(rule: str) -> set[int]:
    if rule == "DAILY":
        return set(range(7))
    if rule == "WEEKDAYS":
        return {0, 1, 2, 3, 4}
    return {int(d) for d in rule.split(":", 1)[1].split(",")}


def _month_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def _first_after(rule: str, after: date) -> date:
    """First occurrence strictly after `after`."""
    if rule.startswith("MONTHLY:"):
        day = int(rule.split(":", 1)[1])
        candidate = _month_day(after.year, after.month, day)
        if candidate > after:
            return candidate
        year, month = (after.year + 1, 1) if after.month == 12 else (after.year, after.month + 1)
        return _month_day(year, month, day)
    allowed = _weekdays(rule)
    d = after + timedelta(days=1)
    for _ in range(8):
        if d.weekday() in allowed:
            return d
        d += timedelta(days=1)
    raise InvalidRecurrence("Regra sem dias válidos.")  # pragma: no cover


def next_occurrence(rule: str, current: date, today: date) -> date:
    """Next date after `current`; when completed late, never schedule in the past."""
    nxt = _first_after(rule, current)
    if nxt < today:
        nxt = _first_after(rule, today - timedelta(days=1))
    return nxt


def first_occurrence(rule: str, today: date) -> date:
    """First date on or after today (used when a recurring task is created without a date)."""
    return _first_after(rule, today - timedelta(days=1))


def describe(rule: str | None) -> str | None:
    if not rule:
        return None
    if rule == "DAILY":
        return "Todo dia"
    if rule == "WEEKDAYS":
        return "Dias úteis (seg a sex)"
    if rule.startswith("MONTHLY:"):
        return f"Todo mês no dia {rule.split(':', 1)[1]}"
    names = [WEEKDAY_NAMES[d] for d in sorted(_weekdays(rule))]
    if len(names) == 1:
        prefix = "Todo" if names[0] in ("sábado", "domingo") else "Toda"
        return f"{prefix} {names[0]}"
    return "Toda " + ", ".join(names[:-1]) + " e " + names[-1]
