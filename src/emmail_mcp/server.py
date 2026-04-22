"""MCP server exposing tools to fetch today's mail, summarize it, and send it."""

from __future__ import annotations

import json
import os
from datetime import date

from mcp.server.fastmcp import FastMCP

from . import graph, salesforce, summarize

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


# ---------------------------------------------------------------------------
# Salesforce tools
# ---------------------------------------------------------------------------


@mcp.tool()
def salesforce_lookup_email(email: str) -> str:
    """Look up a person in Salesforce by their email address.

    Searches both Contacts and Leads and returns matching records.

    Args:
        email: The email address to search for.

    Returns:
        JSON object with 'contacts' and 'leads' arrays.
    """
    contacts = salesforce.find_contacts_by_email(email)
    leads = salesforce.find_leads_by_email(email)
    return json.dumps({"contacts": contacts, "leads": leads}, indent=2, default=str)


@mcp.tool()
def salesforce_search_accounts(name: str) -> str:
    """Search Salesforce Accounts by name (partial match).

    Args:
        name: Account name or partial name to search for.

    Returns:
        JSON array of matching Account records.
    """
    records = salesforce.search_accounts(name)
    return json.dumps(records, indent=2, default=str)


@mcp.tool()
def salesforce_get_account(account_id: str) -> str:
    """Get a Salesforce Account record by its ID.

    Args:
        account_id: The 15- or 18-character Salesforce Account ID.

    Returns:
        JSON object of the Account record.
    """
    record = salesforce.get_account(account_id)
    return json.dumps(record, indent=2, default=str)


@mcp.tool()
def salesforce_get_opportunities(account_id: str) -> str:
    """Get all Opportunities for a Salesforce Account.

    Args:
        account_id: The Salesforce Account ID to fetch Opportunities for.

    Returns:
        JSON array of Opportunity records ordered by close date.
    """
    records = salesforce.get_opportunities(account_id)
    return json.dumps(records, indent=2, default=str)


@mcp.tool()
def salesforce_create_lead(
    first_name: str,
    last_name: str,
    email: str,
    company: str,
    phone: str = "",
    title: str = "",
    lead_source: str = "Email",
    description: str = "",
) -> str:
    """Create a new Lead record in Salesforce.

    Args:
        first_name:  Lead's first name.
        last_name:   Lead's last name.
        email:       Lead's email address.
        company:     Lead's company/organization name (required by Salesforce).
        phone:       Lead's phone number (optional).
        title:       Lead's job title (optional).
        lead_source: How the lead was acquired (default 'Email').
        description: Additional notes about the lead (optional).

    Returns:
        JSON object with the API response including the new Lead's Id.
    """
    result = salesforce.create_lead(
        first_name=first_name,
        last_name=last_name,
        email=email,
        company=company,
        phone=phone,
        title=title,
        lead_source=lead_source,
        description=description,
    )
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def salesforce_log_email(
    subject: str,
    description: str,
    who_id: str = "",
    what_id: str = "",
    activity_date: str = "",
) -> str:
    """Log an email as a completed Task activity in Salesforce.

    Args:
        subject:       Task subject line (e.g. the email subject).
        description:   Task body / email content summary.
        who_id:        WhoId — the Contact or Lead Salesforce ID to link to.
        what_id:       WhatId — the Account, Opportunity, or Case ID to link to.
        activity_date: ISO date (YYYY-MM-DD); defaults to today.

    Returns:
        JSON object with the API response including the new Task's Id.
    """
    result = salesforce.log_email_as_task(
        subject=subject,
        description=description,
        who_id=who_id,
        what_id=what_id,
        activity_date=activity_date,
    )
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def salesforce_get_record(object_type: str, record_id: str) -> str:
    """Get any Salesforce object record by type and ID.

    Args:
        object_type: Salesforce API object name, e.g. 'Contact', 'Account',
                     'Opportunity', 'Lead', 'Case', 'Task'.
        record_id:   The 15- or 18-character Salesforce record ID.

    Returns:
        JSON object of the record.
    """
    record = salesforce.get_record(object_type, record_id)
    return json.dumps(record, indent=2, default=str)


@mcp.tool()
def salesforce_update_record(object_type: str, record_id: str, fields_json: str) -> str:
    """Update fields on any Salesforce object record.

    Args:
        object_type:  Salesforce API object name, e.g. 'Contact', 'Lead'.
        record_id:    The Salesforce record ID to update.
        fields_json:  JSON string of field name → value pairs to update,
                      e.g. '{"Phone": "+1-555-1234", "Title": "VP Sales"}'.

    Returns:
        JSON object with 'success' boolean and 'record_id'.
    """
    fields = json.loads(fields_json)
    success = salesforce.update_record(object_type, record_id, fields)
    return json.dumps({"success": success, "record_id": record_id}, indent=2)


@mcp.tool()
def salesforce_create_record(object_type: str, fields_json: str) -> str:
    """Create any Salesforce object record.

    Args:
        object_type:  Salesforce API object name, e.g. 'Contact', 'Case', 'Task'.
        fields_json:  JSON string of field name → value pairs for the new record,
                      e.g. '{"LastName": "Smith", "Email": "smith@example.com"}'.

    Returns:
        JSON object with the API response including the new record's Id.
    """
    fields = json.loads(fields_json)
    result = salesforce.create_record(object_type, fields)
    return json.dumps(result, indent=2, default=str)


@mcp.tool()
def salesforce_delete_record(object_type: str, record_id: str) -> str:
    """Delete a Salesforce record by type and ID.

    Args:
        object_type: Salesforce API object name, e.g. 'Lead', 'Task'.
        record_id:   The Salesforce record ID to delete.

    Returns:
        JSON object with 'success' boolean and 'record_id'.
    """
    success = salesforce.delete_record(object_type, record_id)
    return json.dumps({"success": success, "record_id": record_id}, indent=2)


@mcp.tool()
def salesforce_query(soql: str) -> str:
    """Execute a SOQL query against Salesforce and return all results.

    Args:
        soql: A valid SOQL query string, e.g.
              "SELECT Id, Name FROM Contact WHERE Email LIKE '%@example.com' LIMIT 10"

    Returns:
        JSON object with 'totalSize' and 'records' array.
    """
    result = salesforce.run_soql_query(soql)
    return json.dumps(result, indent=2, default=str)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
