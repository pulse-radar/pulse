"""Turn a free-form Portuguese WhatsApp message into a task (title, deadline, priority).

Rule-based on purpose: works without any external AI (free tier) and is predictable.
Examples:
    "dia 10/12 reunião às 14 horas na sala de reunião"
        -> "Reunião na sala de reunião", 10/12 14:00
    "amanhã 9h ligar para o fornecedor urgente"
        -> "Ligar para o fornecedor", tomorrow 09:00, URGENT
    "enviar proposta sexta"
        -> "Enviar proposta", next Friday (all day)
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

MONTHS = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7,
    "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6, "jul": 7, "ago": 8, "set": 9,
    "out": 10, "nov": 11, "dez": 12,
}  # fmt: skip
WEEKDAYS = {"segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6}

LEADING_FILLERS = re.compile(
    r"^(?:(?:pulse|ola|oi)[,!:\s]+)?(?:"
    r"(?:me\s+)?lembr(?:e|ar|a)(?:\s+me)?\s+de|lembrete\s*:?|tarefa\s*:|nova\s+tarefa\s*:?|"
    r"cria(?:r)?\s+(?:uma\s+)?tarefa\s*:?|anota(?:r)?\s*:?|adiciona(?:r)?\s*:?|agenda(?:r)?\s*:?"
    r")\s*",
)


@dataclass
class ParsedTask:
    title: str
    due_local: datetime | None  # timezone-aware (local) when found
    due_has_time: bool
    priority: str  # LOW | MEDIUM | HIGH | URGENT
    corrected_year: int | None = None  # a past year that was treated as a typo
    recurrence: str | None = None  # DAILY | WEEKDAYS | WEEKLY:0,2 | MONTHLY:5


def _fold(text: str) -> str:
    """Lowercase without accents, SAME LENGTH as the input (so spans map back)."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[0]
        out.append(base.lower() if len(base.lower()) == 1 else ch.lower())
    return "".join(out)


class _Text:
    """Original text + accent-folded mirror; matched spans get blanked in both."""

    def __init__(self, raw: str) -> None:
        self.raw = list(raw)
        self.folded = _fold(raw)

    def take(self, pattern: str) -> re.Match | None:
        m = re.search(pattern, self.folded)
        if m:
            start, end = m.span()
            for i in range(start, end):
                self.raw[i] = " "
            self.folded = self.folded[:start] + " " * (end - start) + self.folded[end:]
        return m

    def remaining(self) -> str:
        return "".join(self.raw)


_typo_years: list[int] = []


def _resolve_year(day: int, month: int, today: date, year: int | None) -> date | None:
    try:
        if year is not None:
            if year < 100:
                year += 2000
            if year < today.year:
                # Nobody schedules a task years in the past: "28/11/2016" means 2026.
                _typo_years.append(year)
                year = None
            else:
                return date(year, month, day)
        if year is not None:
            return date(year, month, day)
        candidate = date(today.year, month, day)
        return candidate if candidate >= today else date(today.year + 1, month, day)
    except ValueError:
        return None


def _parse_date(t: _Text, today: date) -> date | None:
    # 10/12, 10/12/2026, 10-12-26 (optionally preceded by "dia"/"em"/"no dia")
    m = t.take(r"\b(?:(?:no\s+)?dia\s+|em\s+|para\s+)?(\d{1,2})[/\-.](\d{1,2})(?:[/\-.](\d{2,4}))?\b")
    if m:
        return _resolve_year(int(m.group(1)), int(m.group(2)), today, int(m.group(3)) if m.group(3) else None)
    # 10 de dezembro (de 2026)
    m = t.take(
        r"\b(?:(?:no\s+)?dia\s+)?(\d{1,2})\s+de\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True))
        + r")\b(?:\s+de\s+(\d{4}))?"
    )
    if m:
        return _resolve_year(int(m.group(1)), MONTHS[m.group(2)], today, int(m.group(3)) if m.group(3) else None)
    if t.take(r"\bdepois\s+de\s+amanha\b"):
        return today + timedelta(days=2)
    if t.take(r"\bamanha\b"):
        return today + timedelta(days=1)
    if t.take(r"\bhoje\b"):
        return today
    m = t.take(r"\b(?:daqui\s+a|em)\s+(\d{1,2})\s+dias?\b")
    if m:
        return today + timedelta(days=int(m.group(1)))
    if t.take(r"\b(?:(?:na\s+)?semana\s+que\s+vem|(?:na\s+)?proxima\s+semana)\b"):
        return today + timedelta(days=7 - today.weekday())
    m = t.take(
        r"\b(?:(?:na|no|nesta|neste|esta|este|proxima|proximo|ate)\s+)?(segunda|terca|quarta|quinta|sexta|sabado|domingo)"
        r"(?:[\s-]+feira)?(?:\s+que\s+vem)?\b"
    )
    if m:
        ahead = (WEEKDAYS[m.group(1)] - today.weekday()) % 7 or 7
        return today + timedelta(days=ahead)
    # "dia 10" alone: the next day 10
    m = t.take(r"\b(?:no\s+)?dia\s+(\d{1,2})\b")
    if m:
        day = int(m.group(1))
        for months_ahead in range(0, 3):
            month = (today.month - 1 + months_ahead) % 12 + 1
            year = today.year + (today.month - 1 + months_ahead) // 12
            try:
                candidate = date(year, month, day)
            except ValueError:
                continue
            if candidate >= today:
                return candidate
    return None


def _parse_time(t: _Text) -> time | None:
    if t.take(r"\b(?:as\s+|ao\s+)?meio[\s-]dia\b"):
        return time(12, 0)
    # 14:30, 14h30, 14h, 14 horas, às 9, 3 da tarde
    m = t.take(
        r"\b(?:as\s+|a\s+partir\s+das\s+|ate\s+as\s+|das\s+)?(\d{1,2})(?::(\d{2})|h(\d{2})?|\s*horas?\b)"
        r"(?:\s+(?:da|de)\s+(manha|tarde|noite))?"
    )
    if not m:
        m = t.take(r"\b(?:as|ate\s+as)\s+(\d{1,2})()()(?:\s+(?:da|de)\s+(manha|tarde|noite))?\b")
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or m.group(3) or 0)
    period = m.group(4)
    if period in ("tarde", "noite") and hour < 12:
        hour += 12
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def _parse_priority(t: _Text) -> str:
    if t.take(r"\b(?:e\s+)?(?:urgente|urgencia|prioridade\s+maxima)\b"):
        return "URGENT"
    if t.take(r"\b(?:e\s+)?(?:importante|prioridade\s+alta|alta\s+prioridade)\b"):
        return "HIGH"
    if t.take(r"\b(?:prioridade\s+baixa|baixa\s+prioridade|sem\s+pressa)\b"):
        return "LOW"
    return "MEDIUM"


def _clean_title(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,.;:-–—!")
    folded = _fold(text)
    m = LEADING_FILLERS.match(folded)
    if m:
        text = text[m.end():]
    # Dangling connectors left where a date/time was removed
    text = re.sub(r"(?i)^(?:(?:para|pra|no|na|dia|as|às|em|de|e)\s+)+", "", text.strip())
    text = re.sub(r"(?i)(?:\s+(?:para|pra|no|na|dia|as|às|em|de|e|,))+$", "", text.strip())
    text = re.sub(r"\s+([,.;!?])", r"\1", re.sub(r"\s+", " ", text)).strip(" ,.;:-–—")
    return (text[:1].upper() + text[1:])[:255] if text else ""


_WD = r"(segunda|terca|quarta|quinta|sexta|sabado|domingo)s?(?:[\s-]*feiras?)?"


def _parse_recurrence(t: _Text) -> str | None:
    """Recurrence phrases; must run before the date parser ("todo dia 5" is not "dia 5")."""
    m = t.take(
        r"\b(?:todo\s+dia|todos\s+os\s+dias|mensalmente\s+(?:no\s+)?dia|todo\s+mes\s+(?:no\s+)?dia)\s+(\d{1,2})\b"
        r"(?:\s+de\s+cada\s+mes)?"
    )
    if m and 1 <= int(m.group(1)) <= 31:
        return f"MONTHLY:{int(m.group(1))}"
    if t.take(r"\b(?:de\s+segunda\s+a\s+sexta|(?:em\s+)?dias\s+uteis|todo\s+dia\s+util)\b"):
        return "WEEKDAYS"
    m = t.take(r"\b(?:tod[oa]s?\s+(?:as\s+|os\s+)?)" + _WD + r"((?:\s*(?:,|e)\s*(?:as\s+|os\s+)?" + _WD + r")*)")
    if m:
        names = re.findall(r"segunda|terca|quarta|quinta|sexta|sabado|domingo", m.group(0))
        days = sorted({WEEKDAYS[n] for n in names})
        return "WEEKLY:" + ",".join(map(str, days))
    if t.take(r"\b(?:todos\s+os\s+dias|todo\s+dia|diariamente)\b"):
        return "DAILY"
    if t.take(r"\b(?:toda\s+semana|semanalmente)\b"):
        return "WEEKLY:?"
    if t.take(r"\b(?:todo\s+mes|mensalmente)\b"):
        return "MONTHLY:?"
    return None


def parse_task_message(message: str, now_local: datetime) -> ParsedTask:
    t = _Text(message.strip()[:1000])
    today = now_local.date()
    _typo_years.clear()
    recurrence = _parse_recurrence(t)
    due_date = _parse_date(t, today)
    due_time = _parse_time(t)
    priority = _parse_priority(t)

    if recurrence is not None:
        from app.domain.recurrence import first_occurrence, normalize_rule

        anchor = due_date or today
        if recurrence == "WEEKLY:?":
            recurrence = f"WEEKLY:{anchor.weekday()}"
        elif recurrence == "MONTHLY:?":
            recurrence = f"MONTHLY:{anchor.day}"
        recurrence = normalize_rule(recurrence)
        if due_date is None:
            due_date = first_occurrence(recurrence, today)
            if due_date == today and due_time is not None and due_time <= now_local.time():
                due_date = first_occurrence(recurrence, today + timedelta(days=1))

    due_local: datetime | None = None
    has_time = due_time is not None
    if due_date is None and due_time is not None:
        due_date = today if due_time > now_local.time() else today + timedelta(days=1)
    if due_date is not None:
        due_local = datetime.combine(due_date, due_time or time(12, 0), tzinfo=now_local.tzinfo)

    title = _clean_title(t.remaining())
    if len(title) < 2:
        title = "Tarefa via WhatsApp"
    corrected = _typo_years[0] if _typo_years else None
    return ParsedTask(
        title=title,
        due_local=due_local,
        due_has_time=has_time,
        priority=priority,
        corrected_year=corrected,
        recurrence=recurrence,
    )
