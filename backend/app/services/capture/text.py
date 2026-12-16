"""Turn e-mails, documents and meeting notes into plain text for the Smart Import interpreter."""

from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

from app.integrations.google.client import b64url_decode

MAX_TEXT = 40_000

_TAG_BREAK = re.compile(r"<\s*(br|/p|/div|/li|/tr|/h[1-6])\b[^>]*>", re.I)
_LI = re.compile(r"<\s*li\b[^>]*>", re.I)
_DROP = re.compile(r"<(script|style|head)\b.*?</\1\s*>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")
# Quoted history in replies: everything from "Em <data>, <fulano> escreveu:" / "On ... wrote:" on.
_QUOTE_START = re.compile(
    r"^\s*(?:Em .{5,200}escreveu:|On .{5,200}wrote:|-{2,}\s*(?:Mensagem original|Original Message)\s*-{2,}|De: .+|From: .+)\s*$",
    re.I | re.M,
)


def html_to_text(raw: str) -> str:
    s = _DROP.sub(" ", raw)
    s = _LI.sub("\n• ", s)
    s = _TAG_BREAK.sub("\n", s)
    s = _TAG.sub(" ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t ]+", " ", s)
    s = re.sub(r"\n\s*\n\s*\n+", "\n\n", s)
    return s.strip()


def _strip_quoted(text: str) -> str:
    m = _QUOTE_START.search(text)
    if m and m.start() > 20:
        text = text[: m.start()]
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith(">")]
    return "\n".join(lines).strip()


def _walk_parts(part: dict[str, Any], plain: list[str], rich: list[str]) -> None:
    mime = part.get("mimeType", "")
    data = (part.get("body") or {}).get("data")
    if data and not (part.get("filename") or ""):
        decoded = b64url_decode(data).decode("utf-8", errors="replace")
        if mime == "text/plain":
            plain.append(decoded)
        elif mime == "text/html":
            rich.append(decoded)
    for sub in part.get("parts") or []:
        _walk_parts(sub, plain, rich)


def email_fields(message: dict[str, Any]) -> dict[str, str]:
    payload = message.get("payload") or {}
    headers = {h.get("name", "").lower(): h.get("value", "") for h in payload.get("headers") or []}
    plain: list[str] = []
    rich: list[str] = []
    _walk_parts(payload, plain, rich)
    body = "\n".join(plain) if plain else html_to_text("\n".join(rich))
    body = _strip_quoted(body) or (message.get("snippet") or "")
    return {
        "subject": (headers.get("subject") or "(sem assunto)").strip()[:250],
        "from": headers.get("from", "")[:250],
        "date": headers.get("date", "")[:100],
        "body": body[:MAX_TEXT],
    }


def email_to_import_text(fields: dict[str, str]) -> str:
    """Subject first: a labelled e-mail with no explicit list still yields its subject as a task."""
    return f"{fields['subject']}\n\n{fields['body']}".strip()


def _fold(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", value.lower()) if unicodedata.category(c) != "Mn")


MEETING_NAME = re.compile(
    r"(anota[cç][oõ]es do gemini|notes by gemini|transcri[cç][aã]o|transcript|ata de reuni[aã]o|meeting notes)", re.I
)
# Headings that open the action-item section of Gemini notes, Zoom/Teams summaries and minutes.
_ACTION_HEADINGS = (
    "proximas etapas", "proximos passos", "next steps", "itens de acao", "action items", "acoes",
    "encaminhamentos", "tarefas", "pendencias", "to-do", "todo", "follow-up", "follow up",
)
_OTHER_HEADINGS = (
    "resumo", "summary", "detalhes", "details", "participantes", "attendees", "transcricao", "transcript",
    "decisoes", "decisions", "anexos", "attachments",
)


def _heading_key(line: str) -> str:
    return re.sub(r"[^a-z\- ]", "", _fold(line)).strip()


def meeting_action_section(text: str) -> str | None:
    """The 'Próximas etapas / Action items' part of a meeting document, or None if absent."""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    for line in lines:
        key = _heading_key(line)
        short = len(key) <= 40
        if short and any(key == h or key.startswith(h + " ") for h in _ACTION_HEADINGS):
            inside = True
            continue
        if inside and short and key and any(key == h or key.startswith(h + " ") for h in _OTHER_HEADINGS):
            break
        if inside:
            out.append(line)
    section = "\n".join(out).strip()
    return section or None


def meeting_payload_to_text(payload: dict[str, Any]) -> tuple[str, str]:
    """Generic meeting webhook body → (title, text). Accepts the shapes most tools send."""
    meeting = payload.get("meeting") if isinstance(payload.get("meeting"), dict) else payload
    title = str(meeting.get("title") or meeting.get("topic") or meeting.get("name") or "Reunião")[:200]
    items = (
        meeting.get("action_items") or meeting.get("actionItems") or meeting.get("tasks")
        or meeting.get("next_steps") or meeting.get("nextSteps") or []
    )
    lines: list[str] = []
    if isinstance(items, str):
        lines.extend(ln for ln in items.splitlines() if ln.strip())
    elif isinstance(items, list):
        for it in items:
            if isinstance(it, str):
                lines.append(it)
            elif isinstance(it, dict):
                text = str(it.get("text") or it.get("title") or it.get("task") or it.get("description") or "").strip()
                if not text:
                    continue
                who = it.get("assignee") or it.get("owner") or it.get("responsible")
                due = it.get("due") or it.get("due_date") or it.get("dueDate")
                if who:
                    text += f" @{str(who).strip()}"
                if due:
                    text += f" até {str(due).strip()}"
                lines.append(text)
    body = "\n".join(f"- {ln.strip().lstrip('-•* ').strip()}" for ln in lines if ln.strip())
    if not body:
        notes = str(meeting.get("summary") or meeting.get("notes") or meeting.get("transcript") or "")
        body = meeting_action_section(notes) or notes
    return title, body[:MAX_TEXT].strip()
