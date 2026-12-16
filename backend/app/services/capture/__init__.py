"""Automatic capture of tasks from Gmail, Google Drive, Google Agenda and meetings.

Flow (see docs/AUTO-CAPTURE.md):

    Google push / meeting webhook / tick ──► sync.py (incremental, deduped)
        ├─ free text (e-mail, document, meeting notes) ──► ImportJob (existing Smart Import)
        │      └─ after analysis: ingest.after_analysis() → auto-confirm (AUTO) or review (REVIEW)
        └─ calendar event ──► task created/updated/cancelled directly (follows the event)
"""
