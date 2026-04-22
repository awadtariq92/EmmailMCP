"""Salesforce API client for EmmailMCP.

Authenticates via username + password + security token (or a Connected App).
All credentials are sourced from environment variables.

Required env vars:
    SF_USERNAME         Salesforce login username
    SF_PASSWORD         Salesforce login password
    SF_SECURITY_TOKEN   Security token appended to the password (can be empty
                        if the org trusts the calling IP)

Optional env vars:
    SF_DOMAIN           'login' (production, default) or 'test' (sandbox)
    SF_CLIENT_ID        Connected App consumer key (for OAuth client-credentials)
    SF_CLIENT_SECRET    Connected App consumer secret
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

from simple_salesforce import Salesforce, SalesforceAuthenticationFailed


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

def _client() -> Salesforce:
    """Return an authenticated Salesforce session built from env vars."""
    username = os.environ.get("SF_USERNAME")
    password = os.environ.get("SF_PASSWORD")
    if not username or not password:
        raise ValueError(
            "SF_USERNAME and SF_PASSWORD environment variables are required."
        )

    security_token = os.environ.get("SF_SECURITY_TOKEN", "")
    domain = os.environ.get("SF_DOMAIN", "login")
    client_id = os.environ.get("SF_CLIENT_ID")
    client_secret = os.environ.get("SF_CLIENT_SECRET")

    kwargs: dict[str, Any] = dict(
        username=username,
        password=password,
        security_token=security_token,
        domain=domain,
    )
    if client_id and client_secret:
        kwargs["consumer_key"] = client_id
        kwargs["consumer_secret"] = client_secret

    try:
        return Salesforce(**kwargs)
    except SalesforceAuthenticationFailed as exc:
        raise RuntimeError(f"Salesforce authentication failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Contact & Lead lookups
# ---------------------------------------------------------------------------

def find_contacts_by_email(email: str) -> list[dict[str, Any]]:
    """Return Contact records whose Email field matches *email*."""
    sf = _client()
    soql = (
        "SELECT Id, FirstName, LastName, Email, Phone, Title, Department, "
        "AccountId, Account.Name "
        f"FROM Contact WHERE Email = '{_esc(email)}' LIMIT 10"
    )
    return _records(sf.query(soql))


def find_leads_by_email(email: str) -> list[dict[str, Any]]:
    """Return unconverted Lead records whose Email field matches *email*."""
    sf = _client()
    soql = (
        "SELECT Id, FirstName, LastName, Email, Phone, Company, Title, "
        "Status, LeadSource "
        f"FROM Lead WHERE Email = '{_esc(email)}' AND IsConverted = false LIMIT 10"
    )
    return _records(sf.query(soql))


# ---------------------------------------------------------------------------
# Account operations
# ---------------------------------------------------------------------------

def get_account(account_id: str) -> dict[str, Any]:
    """Return an Account record by its Salesforce ID."""
    sf = _client()
    return dict(sf.Account.get(account_id))


def search_accounts(name: str) -> list[dict[str, Any]]:
    """Return Account records whose Name contains *name* (case-insensitive LIKE)."""
    sf = _client()
    soql = (
        "SELECT Id, Name, Type, Industry, Phone, Website, "
        "BillingCity, BillingCountry, Owner.Name "
        f"FROM Account WHERE Name LIKE '%{_esc(name)}%' LIMIT 10"
    )
    return _records(sf.query(soql))


# ---------------------------------------------------------------------------
# Opportunity operations
# ---------------------------------------------------------------------------

def get_opportunities(account_id: str) -> list[dict[str, Any]]:
    """Return all Opportunities linked to *account_id*, ordered by close date."""
    sf = _client()
    soql = (
        "SELECT Id, Name, StageName, Amount, CloseDate, Probability, Owner.Name "
        f"FROM Opportunity WHERE AccountId = '{_esc(account_id)}' "
        "ORDER BY CloseDate ASC LIMIT 25"
    )
    return _records(sf.query(soql))


# ---------------------------------------------------------------------------
# Lead creation
# ---------------------------------------------------------------------------

def create_lead(
    first_name: str,
    last_name: str,
    email: str,
    company: str,
    phone: str = "",
    title: str = "",
    lead_source: str = "Email",
    description: str = "",
) -> dict[str, Any]:
    """Create a Lead record and return the API response (includes new Id)."""
    sf = _client()
    payload: dict[str, Any] = {
        "FirstName": first_name,
        "LastName": last_name,
        "Email": email,
        "Company": company,
        "LeadSource": lead_source,
    }
    if phone:
        payload["Phone"] = phone
    if title:
        payload["Title"] = title
    if description:
        payload["Description"] = description
    return dict(sf.Lead.create(payload))


# ---------------------------------------------------------------------------
# Generic record operations
# ---------------------------------------------------------------------------

def get_record(object_type: str, record_id: str) -> dict[str, Any]:
    """Return any sObject record by type name and Salesforce ID."""
    sf = _client()
    return dict(getattr(sf, object_type).get(record_id))


def update_record(object_type: str, record_id: str, fields: dict[str, Any]) -> bool:
    """Update *fields* on a record; returns True when Salesforce responds 204."""
    sf = _client()
    result = getattr(sf, object_type).update(record_id, fields)
    return result == 204


def delete_record(object_type: str, record_id: str) -> bool:
    """Delete a record by type and ID; returns True on success (204)."""
    sf = _client()
    result = getattr(sf, object_type).delete(record_id)
    return result == 204


def create_record(object_type: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Create any sObject record and return the API response."""
    sf = _client()
    return dict(getattr(sf, object_type).create(fields))


# ---------------------------------------------------------------------------
# Task / Activity logging
# ---------------------------------------------------------------------------

def log_email_as_task(
    subject: str,
    description: str,
    who_id: str = "",
    what_id: str = "",
    activity_date: str = "",
    status: str = "Completed",
) -> dict[str, Any]:
    """Create a Task of subtype Email, linking it to a Contact/Lead and/or record.

    Args:
        who_id:        WhoId — Contact or Lead Salesforce ID.
        what_id:       WhatId — Account, Opportunity, or Case Salesforce ID.
        activity_date: ISO date string (YYYY-MM-DD); defaults to today.
        status:        Task status, e.g. 'Completed' or 'Not Started'.
    """
    sf = _client()
    payload: dict[str, Any] = {
        "Subject": subject,
        "Description": description,
        "Status": status,
        "TaskSubtype": "Email",
        "ActivityDate": activity_date or date.today().isoformat(),
    }
    if who_id:
        payload["WhoId"] = who_id
    if what_id:
        payload["WhatId"] = what_id
    return dict(sf.Task.create(payload))


# ---------------------------------------------------------------------------
# SOQL query interface
# ---------------------------------------------------------------------------

def run_soql_query(soql: str) -> dict[str, Any]:
    """Execute an arbitrary SOQL query (uses query_all to page through results).

    Returns a dict with ``totalSize`` and ``records`` keys.
    """
    sf = _client()
    result = sf.query_all(soql)
    return {
        "totalSize": result.get("totalSize", 0),
        "records": result.get("records", []),
    }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _records(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract the records list from a Salesforce query response."""
    return raw.get("records", [])


def _esc(value: str) -> str:
    """Minimal SOQL string escaping (single-quotes only)."""
    return value.replace("'", "\\'")
