"""Claude-powered email summarizer."""

from __future__ import annotations

from typing import Any

import anthropic

MODEL = "claude-opus-4-7"

SYSTEM_PROMPT = """You are an email triage assistant. Given today's emails, produce a crisp daily summary.

Structure the output as HTML fragments (no <html>/<body> wrapper) with these sections in order:
1. <h2>TL;DR</h2> — 1-2 sentence overview of the day's mail
2. <h2>Action required</h2> — an <ul> of items that need a reply, decision, or scheduling. Each <li> should name the sender and the ask in one line.
3. <h2>FYI</h2> — an <ul> of informational / automated / update emails (brief)
4. <h2>Noise</h2> — one line summarizing promotional / newsletter / spam count; omit if none

Rules:
- Group items from the same sender when relevant.
- Keep sender names and subjects intact so the reader can find the original email.
- If a section has no items, omit the section entirely.
- Be concise; no preamble, no sign-off."""


def summarize_emails(emails: list[dict[str, Any]]) -> str:
    client = anthropic.Anthropic()
    formatted = _format_emails(emails)
    response = client.messages.create(
        model=MODEL,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Here are {len(emails)} emails received today. Summarize them:\n\n{formatted}",
            }
        ],
    )
    return next(block.text for block in response.content if block.type == "text")


def _format_emails(emails: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for i, email in enumerate(emails, 1):
        sender = email.get("from", {}).get("emailAddress", {})
        name = sender.get("name", "Unknown")
        addr = sender.get("address", "")
        subject = email.get("subject") or "(no subject)"
        preview = (email.get("bodyPreview") or "").strip()[:500]
        received = email.get("receivedDateTime", "")
        unread = " [UNREAD]" if not email.get("isRead", True) else ""
        lines.append(f"--- Email {i}{unread} ---")
        lines.append(f"From: {name} <{addr}>")
        lines.append(f"Subject: {subject}")
        lines.append(f"Received: {received}")
        lines.append(f"Preview: {preview}")
        lines.append("")
    return "\n".join(lines)
