"""MCP server exposing tools to fetch today's mail, summarize it, and send it."""

from __future__ import annotations

import json
import os
from datetime import date

from mcp.server.fastmcp import FastMCP

from . import graph, summarize

mcp = FastMCP("emmail")


@mcp.tool()
def fetch_todays_emails(folder: str = "Inbox") -> str:
    """Fetch today's emails from the signed-in Outlook/Microsoft 365 mailbox.

    Args:
        folder: Mail folder to read (default "Inbox").

    Returns:
        JSON array of email objects (id, subject, from, bodyPreview, receivedDateTime, isRead, webLink).
    """
    emails = graph.list_todays_emails(folder=folder)
    return json.dumps(emails, indent=2)


@mcp.tool()
def summarize_emails(emails_json: str) -> str:
    """Summarize a batch of emails using Claude.

    Args:
        emails_json: JSON string produced by fetch_todays_emails.

    Returns:
        HTML-fragment summary suitable for dropping into an email body.
    """
    emails = json.loads(emails_json)
    return summarize.summarize_emails(emails)


@mcp.tool()
def send_summary_email(to: str, subject: str, body_html: str) -> str:
    """Send an email via Microsoft Graph using the signed-in mailbox.

    Args:
        to: Recipient email address.
        subject: Email subject line.
        body_html: HTML body of the email.
    """
    graph.send_email(to, subject, body_html)
    return f"Sent to {to}"


@mcp.tool()
def run_daily_summary(to: str | None = None, folder: str = "Inbox") -> str:
    """Fetch today's emails, summarize them with Claude, and send the result.

    Args:
        to: Recipient address. Falls back to DEFAULT_SUMMARY_RECIPIENT env var.
        folder: Mail folder to read (default "Inbox").
    """
    recipient = to or os.environ.get("DEFAULT_SUMMARY_RECIPIENT")
    if not recipient:
        raise ValueError(
            "No recipient: pass `to`, or set DEFAULT_SUMMARY_RECIPIENT in the environment."
        )

    emails = graph.list_todays_emails(folder=folder)
    today = date.today().isoformat()

    if not emails:
        graph.send_email(
            recipient,
            f"Daily email summary — {today} — no new mail",
            "<p>No emails received today.</p>",
        )
        return f"No emails today; empty-day summary sent to {recipient}"

    summary_html = summarize.summarize_emails(emails)
    body = (
        f"<p><em>Summary of {len(emails)} emails received today ({today}).</em></p>\n"
        f"{summary_html}"
    )
    graph.send_email(recipient, f"Daily email summary — {today}", body)
    return f"Summarized {len(emails)} emails and sent summary to {recipient}"


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
