"""
GTM Engine — Google Sheets Integration
Read/write leads to a Google Sheet using gspread + service account auth.
"""

import logging
from datetime import datetime

import gspread
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd

import config

logger = logging.getLogger(__name__)

SCOPES = [
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive",
]


def connect_sheet(creds_path=None, sheet_name=None):
    """
    Authenticate via service account and return a gspread worksheet.
    Creates the spreadsheet if it doesn't exist.
    """
    creds_path = creds_path or config.GOOGLE_SHEETS_CREDS_PATH
    sheet_name = sheet_name or config.GOOGLE_SHEET_NAME

    creds = ServiceAccountCredentials.from_json_keyfile_name(creds_path, SCOPES)
    client = gspread.authorize(creds)

    try:
        spreadsheet = client.open(sheet_name)
        logger.info("Opened existing sheet: %s", sheet_name)
    except gspread.SpreadsheetNotFound:
        spreadsheet = client.create(sheet_name)
        logger.info("Created new sheet: %s", sheet_name)

    worksheet = spreadsheet.sheet1
    return worksheet


def initialize_sheet(worksheet):
    """
    Ensure the sheet has the correct header row.
    """
    existing = worksheet.row_values(1)
    if existing != config.SHEET_COLUMNS:
        worksheet.clear()
        worksheet.append_row(config.SHEET_COLUMNS)
        logger.info("Initialized sheet with %d columns", len(config.SHEET_COLUMNS))


def get_existing_leads(worksheet):
    """
    Read all existing leads from the sheet into a DataFrame.
    """
    records = worksheet.get_all_records()
    if not records:
        return pd.DataFrame(columns=config.SHEET_COLUMNS)
    return pd.DataFrame(records)


def push_leads(worksheet, leads, dry_run=False):
    """
    Push scored leads to the Google Sheet.
    Deduplicates by company name + website.

    Args:
        worksheet: gspread worksheet object
        leads: list of enriched lead dicts
        dry_run: if True, only returns the DataFrame without writing
    Returns:
        DataFrame of new leads that were pushed
    """
    # Prepare rows
    rows = []
    today = datetime.now().strftime("%Y-%m-%d")

    for lead in leads:
        profile = lead.get("competitor_profile", {})
        caps = profile.get("capabilities", {})
        tools = profile.get("tools_detected", [])

        row = {
            "Company Name":         lead.get("company_name", ""),
            "Website":              lead.get("website", ""),
            "Region":               lead.get("region", "") or lead.get("website_data", {}).get("region", ""),
            "Industry":             lead.get("industry", ""),
            "Headcount (Est.)":     lead.get("headcount_est") or lead.get("website_data", {}).get("headcount_est", ""),
            "Competitor Tool":      ", ".join(tools) if tools else "",
            "Kubernetes":           "Yes" if profile.get("kubernetes") else "No",
            "APM":                  "Yes" if caps.get("APM") else "No",
            "RUM":                  "Yes" if caps.get("RUM") else "No",
            "Database Monitoring":  "Yes" if caps.get("Database Monitoring") else "No",
            "Infra Monitoring":     "Yes" if caps.get("Infra Monitoring") else "No",
            "Log Monitoring":       "Yes" if caps.get("Log Monitoring") else "No",
            "Hiring DevOps":        "Yes" if lead.get("raw_data", {}).get("hiring_devops") else "No",
            "Recent Funding":       "Yes" if lead.get("raw_data", {}).get("recent_funding") else "No",
            "Lead Score":           lead.get("lead_score", 0),
            "Lead Tier":            lead.get("lead_tier", "Cold"),
            "Est. Renewal Window":  lead.get("renewal_window", "Unknown"),
            "Outreach Angle":       lead.get("outreach_angle", ""),
            "Source":               lead.get("source", ""),
            "First Seen":           today,
            "Last Updated":         today,
        }
        rows.append(row)

    new_leads_df = pd.DataFrame(rows, columns=config.SHEET_COLUMNS)

    if dry_run:
        logger.info("DRY RUN — %d leads prepared (not pushed)", len(new_leads_df))
        return new_leads_df

    # Deduplicate against existing
    try:
        existing_df = get_existing_leads(worksheet)
    except Exception:
        existing_df = pd.DataFrame(columns=config.SHEET_COLUMNS)

    if not existing_df.empty:
        existing_keys = set(
            (existing_df["Company Name"] + "|" + existing_df["Website"]).str.lower()
        )
        new_keys = (new_leads_df["Company Name"] + "|" + new_leads_df["Website"]).str.lower()
        mask = ~new_keys.isin(existing_keys)
        new_leads_df = new_leads_df[mask]

    if new_leads_df.empty:
        logger.info("No new leads to push (all duplicates)")
        return new_leads_df

    # Append rows to sheet (convert all values to strings for gspread)
    for _, row in new_leads_df.iterrows():
        values = [str(v) if v is not None else "" for v in row.tolist()]
        worksheet.append_row(values)

    logger.info("Pushed %d new leads to Google Sheets", len(new_leads_df))
    return new_leads_df


def format_leads_table(leads):
    """
    Format leads as a pretty console table for dry-run output.
    """
    rows = []
    for lead in leads:
        profile = lead.get("competitor_profile", {})
        tools = profile.get("tools_detected", [])
        rows.append({
            "Company":      lead.get("company_name", "")[:30],
            "Score":        lead.get("lead_score", 0),
            "Tier":         lead.get("lead_tier", ""),
            "Competitor":   ", ".join(tools)[:25] if tools else "-",
            "K8s":          "✓" if profile.get("kubernetes") else "-",
            "Renewal":      lead.get("renewal_window", "?")[:10],
            "Source":       lead.get("source", "")[:20],
        })
    df = pd.DataFrame(rows)
    return df.to_string(index=False)
