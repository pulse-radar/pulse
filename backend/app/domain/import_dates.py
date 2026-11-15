"""
Deterministic pt-BR date/time expression parser used by the Smart Import engine.

Every interpretation is made against an EXPLICIT reference date (the user's
local "today") — never `date.today()` — and every result carries its provenance:

- EXTRACTED  — the full date is written in the text ("20/11/2026", "2026-11-20").
- INFERRED   — derived by a documented rule ("amanhã", "sexta-feira", "20/11" without year).
- AMBIGUOUS  — more than one plausible reading ("próxima sexta"); a best candidate
               and the alternatives are returned, and the UI requires confirmation.

The parser never invents a date: if no rule matches, nothing is returned.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Literal

from app.domain.enums import FieldSource

DateFormat = Literal["DMY", "MDY", "YMD"]

MONTHS: dict[str, int] = {
    "janeiro": 1, "jan": 1,
    "fevereiro": 2, "fev": 2,
    "marco": 3, "mar": 3,
    "abril": 4, "abr": 4,
    "maio": 5, "mai": 5,
    "junho": 6, "jun": 6,
    "julho": 7, "jul": 7,
    "agosto": 8, "ago": 8,
    "setembro": 9, "set": 9,
    "outubro": 10, "out": 10,
    "novembro": 11, "nov": 11,
    "dezembro": 12, "dez": 12,
}

WEEKDAYS: dict[str, int] = {
    "segunda": 0, "terca": 1, "quarta": 2, "quinta": 3, "sexta": 4, "sabado": 5, "domingo": 6,
}

WEEKDAY_LABELS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def strip_accents(value: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", value) if unicodedata.category(ch) != "Mn"
    )


@dataclass
class DateMatch:
    start: int
    end: int
    text: str
    value: date | None
    source: FieldSource
    time_value: time | None = None
    alternatives: list[date] = field(default_factory=list)
    note: str | None = None


@dataclass
class TimeMatch:
    start: int
    end: int
    text: str
    value: time


def _safe_date(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _infer_year(month: int, day: int, reference: date) -> tuple[date | None, str | None]:
    """Pick the year that places the date closest to the reference date."""
    candidates = [
        c for c in (_safe_date(reference.year + off, month, day) for off in (-1, 0, 1)) if c
    ]
    if not candidates:
        return None, None
    best = min(candidates, key=lambda c: abs((c - reference).days))
    return best, f"Ano não informado; considerado {best.year}."


def _expand_year(y: int) -> int:
    return 2000 + y if y < 100 else y


# --- Regexes operate on the accent-stripped, lower-cased text (same length as source) ---

_RE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_RE_NUMERIC = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})(?:[/.\-](\d{2,4}))?\b")
_RE_LONG = re.compile(
    r"\b(\d{1,2})(?:\s*o)?\s+de\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
    r"(?:\s+de\s+(\d{4}))?\b"
)
_RE_RELATIVE = re.compile(r"\b(depois de amanha|amanha|hoje)\b")
_RE_WEEKDAY = re.compile(
    r"\b(?:(proxima|proximo|nesta|neste|esta|este|na|no)\s+)?"
    r"(segunda|terca|quarta|quinta|sexta|sabado|domingo)(?:-feira|\s+feira)?"
    r"(\s+que\s+vem)?\b"
)
_RE_VAGUE = re.compile(r"\b(proxima semana|semana que vem|mes que vem|proximo mes|em breve)\b")
_RE_END_OF_MONTH = re.compile(r"\b(fim|final) do mes\b")

_RE_TIME = re.compile(
    r"(?:\bas\s+)?\b([01]?\d|2[0-3])(?::([0-5]\d)|h([0-5]\d)?)(?![\d/])"
)
_RE_TIME_AS = re.compile(r"\bas\s+([01]?\d|2[0-3])\b(?!\s*(?:de|/|:|\d))")


def _normalize(text: str) -> str:
    # strip_accents preserves length for Latin text composed in NFC, which is what we feed it.
    stripped = strip_accents(unicodedata.normalize("NFC", text)).lower()
    if len(stripped) != len(text):
        # Fallback: per-character mapping to keep offsets aligned.
        stripped = "".join(strip_accents(ch).lower()[:1] or " " for ch in text)
    return stripped


def find_times(text: str) -> list[TimeMatch]:
    norm = _normalize(text)
    found: list[TimeMatch] = []
    for m in _RE_TIME.finditer(norm):
        hour = int(m.group(1))
        minute = int(m.group(2) or m.group(3) or 0)
        found.append(TimeMatch(m.start(), m.end(), text[m.start():m.end()], time(hour, minute)))
    for m in _RE_TIME_AS.finditer(norm):
        if any(t.start <= m.start() < t.end for t in found):
            continue
        found.append(
            TimeMatch(m.start(), m.end(), text[m.start():m.end()], time(int(m.group(1)), 0))
        )
    return sorted(found, key=lambda t: t.start)


def find_dates(
    text: str,
    reference: date,
    date_format: DateFormat = "DMY",
) -> list[DateMatch]:
    """Return every date expression found in `text`, ordered by position."""
    norm = _normalize(text)
    matches: list[DateMatch] = []
    taken: list[tuple[int, int]] = []

    def overlaps(s: int, e: int) -> bool:
        return any(s < te and e > ts for ts, te in taken)

    def add(match: DateMatch) -> None:
        if overlaps(match.start, match.end):
            return
        taken.append((match.start, match.end))
        matches.append(match)

    for m in _RE_ISO.finditer(norm):
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            add(DateMatch(m.start(), m.end(), text[m.start():m.end()], d, FieldSource.EXTRACTED))

    for m in _RE_LONG.finditer(norm):
        day, month = int(m.group(1)), MONTHS[m.group(2)]
        if m.group(3):
            d = _safe_date(int(m.group(3)), month, day)
            if d:
                add(DateMatch(m.start(), m.end(), text[m.start():m.end()], d, FieldSource.EXTRACTED))
        else:
            d, note = _infer_year(month, day, reference)
            if d:
                add(DateMatch(m.start(), m.end(), text[m.start():m.end()], d, FieldSource.INFERRED, note=note))

    for m in _RE_NUMERIC.finditer(norm):
        a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
        # Avoid reading times such as "14.30" or decimals as dates when no year is present.
        if c is None and m.group(0).count(".") == 1:
            continue
        if date_format == "MDY":
            month, day = a, b
        else:
            day, month = a, b
        if c is not None:
            d = _safe_date(_expand_year(int(c)), month, day)
            if d:
                add(DateMatch(m.start(), m.end(), text[m.start():m.end()], d, FieldSource.EXTRACTED))
        else:
            d, note = _infer_year(month, day, reference)
            if d:
                add(DateMatch(m.start(), m.end(), text[m.start():m.end()], d, FieldSource.INFERRED, note=note))

    for m in _RE_RELATIVE.finditer(norm):
        word = m.group(1)
        offset = {"hoje": 0, "amanha": 1, "depois de amanha": 2}[word]
        d = reference + timedelta(days=offset)
        add(
            DateMatch(
                m.start(), m.end(), text[m.start():m.end()], d, FieldSource.INFERRED,
                note=f"Interpretado a partir da data de referência {reference.strftime('%d/%m/%Y')}.",
            )
        )

    for m in _RE_WEEKDAY.finditer(norm):
        prefix, wd_name, que_vem = m.group(1), m.group(2), m.group(3)
        target = WEEKDAYS[wd_name]
        delta = (target - reference.weekday()) % 7
        label = WEEKDAY_LABELS[target]
        if prefix in ("proxima", "proximo") or que_vem:
            first = reference + timedelta(days=delta if delta > 0 else 7)
            second = first + timedelta(days=7)
            add(
                DateMatch(
                    m.start(), m.end(), text[m.start():m.end()], first, FieldSource.AMBIGUOUS,
                    alternatives=[first, second],
                    note=(
                        f"\"{text[m.start():m.end()].strip()}\" pode significar "
                        f"{first.strftime('%d/%m')} ou {second.strftime('%d/%m')}. Confirme a data."
                    ),
                )
            )
        else:
            d = reference + timedelta(days=delta)
            note = f"Próxima {label} a partir de {reference.strftime('%d/%m/%Y')}."
            source = FieldSource.INFERRED
            alternatives: list[date] = []
            if delta == 0 and prefix not in ("nesta", "neste", "esta", "este"):
                # "sexta" said on a Friday: today or next week?
                source = FieldSource.AMBIGUOUS
                alternatives = [d, d + timedelta(days=7)]
                note = f"Hoje já é {label}; pode ser hoje ou daqui a uma semana. Confirme a data."
            add(
                DateMatch(
                    m.start(), m.end(), text[m.start():m.end()], d, source,
                    alternatives=alternatives, note=note,
                )
            )

    for m in _RE_END_OF_MONTH.finditer(norm):
        nxt = date(reference.year + (reference.month // 12), reference.month % 12 + 1, 1)
        d = nxt - timedelta(days=1)
        add(
            DateMatch(
                m.start(), m.end(), text[m.start():m.end()], d, FieldSource.INFERRED,
                note="Considerado o último dia do mês corrente.",
            )
        )

    for m in _RE_VAGUE.finditer(norm):
        add(
            DateMatch(
                m.start(), m.end(), text[m.start():m.end()], None, FieldSource.AMBIGUOUS,
                note=f"\"{text[m.start():m.end()]}\" não indica um dia específico. Informe a data.",
            )
        )

    return sorted(matches, key=lambda x: x.start)


# --- Tabular cell parsing --------------------------------------------------------------

_RE_CELL_DATETIME = re.compile(
    r"^\s*(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})(?:[ T]+(\d{1,2}):(\d{2})(?::\d{2})?)?\s*$"
)


@dataclass
class CellDate:
    value: date | None
    time_value: time | None
    source: FieldSource
    note: str | None = None


def parse_cell_date(raw: object, reference: date, date_format: DateFormat = "DMY") -> CellDate:
    """
    Parse a spreadsheet/CSV cell. Native Excel dates arrive as datetime objects
    (openpyxl already converts the serial number using the workbook epoch).
    """
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return CellDate(None, None, FieldSource.MISSING)
    if isinstance(raw, datetime):
        t = raw.time()
        has_time = (t.hour, t.minute, t.second) != (0, 0, 0)
        return CellDate(raw.date(), t.replace(second=0, microsecond=0) if has_time else None, FieldSource.EXTRACTED)
    if isinstance(raw, date):
        return CellDate(raw, None, FieldSource.EXTRACTED)
    if isinstance(raw, time):
        return CellDate(None, raw, FieldSource.AMBIGUOUS, "A célula contém apenas um horário, sem data.")
    if isinstance(raw, (int, float)):
        return CellDate(
            None, None, FieldSource.AMBIGUOUS,
            "Valor numérico não reconhecido como data. Verifique o formato da coluna.",
        )

    text = str(raw).strip()
    m = _RE_CELL_DATETIME.match(text)
    if m:
        p1, p2, p3 = m.group(1), m.group(2), m.group(3)
        if len(p1) == 4:  # YYYY-MM-DD regardless of the selected format
            y, mo, d = int(p1), int(p2), int(p3)
        elif date_format == "MDY":
            mo, d, y = int(p1), int(p2), _expand_year(int(p3))
        elif date_format == "YMD":
            y, mo, d = _expand_year(int(p1)), int(p2), int(p3)
        else:
            d, mo, y = int(p1), int(p2), _expand_year(int(p3))
        parsed = _safe_date(y, mo, d)
        if parsed is None:
            return CellDate(None, None, FieldSource.AMBIGUOUS, f"\"{text}\" não é uma data válida no formato escolhido.")
        t = time(int(m.group(4)), int(m.group(5))) if m.group(4) else None
        return CellDate(parsed, t, FieldSource.EXTRACTED)

    # Free text inside a cell ("amanhã", "20 de novembro", "sexta 14h").
    found = find_dates(text, reference, date_format)
    if found:
        first = found[0]
        times = find_times(text)
        return CellDate(first.value, times[0].value if times else None, first.source, first.note)
    return CellDate(None, None, FieldSource.AMBIGUOUS, f"\"{text}\" não foi reconhecido como data.")
