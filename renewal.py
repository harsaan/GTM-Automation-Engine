"""
GTM Engine — Renewal Prediction
Heuristic-based competitor contract renewal window estimator.
"""

import logging
from datetime import datetime, timedelta

from dateutil.relativedelta import relativedelta

import config

logger = logging.getLogger(__name__)


def estimate_renewal_window(lead):
    """
    Estimate when a company's contract with their current competitor tool
    might be up for renewal.

    Heuristics used:
    1. Typical contract length per competitor (config.COMPETITOR_CONTRACT_YEARS)
    2. First-seen date as proxy for "when did they start using the tool"
    3. Churn signals that suggest early renewal / migration

    Returns a string like "Q2 2027", "Q1 2026", or "Unknown".
    """
    profile = lead.get("competitor_profile", {})
    tools = profile.get("tools_detected", [])

    if not tools:
        return "Unknown"

    # Use the primary (first detected) tool
    primary_tool = tools[0]
    contract_years = config.COMPETITOR_CONTRACT_YEARS.get(primary_tool, 0)

    # Open-source / free tools — no contract cycle
    if contract_years == 0:
        return "Open Source — No Contract"

    # Base date: use first_seen if available, otherwise assume started ~1 year ago
    first_seen = lead.get("first_seen")
    if first_seen:
        try:
            base_date = datetime.strptime(first_seen, "%Y-%m-%d")
        except (ValueError, TypeError):
            base_date = datetime.now() - relativedelta(years=1)
    else:
        base_date = datetime.now() - relativedelta(years=1)

    # Estimate renewal: base_date + contract_years
    renewal_date = base_date + relativedelta(years=contract_years)

    # If renewal is in the past, roll forward by contract length
    now = datetime.now()
    while renewal_date < now:
        renewal_date += relativedelta(years=contract_years)

    # Adjust if churn signals are present (pull renewal window earlier)
    churn_signals = detect_churn_signals(lead)
    if len(churn_signals) >= 2:
        renewal_date -= relativedelta(months=3)  # Likely to churn sooner
        if renewal_date < now:
            renewal_date = now + relativedelta(months=1)

    return _date_to_quarter(renewal_date)


def detect_churn_signals(lead):
    """
    Detect signals that suggest a company might be churning from their
    current observability tool.

    Returns a list of detected churn signal descriptions.
    """
    signals = []
    profile = lead.get("competitor_profile", {})
    raw = lead.get("raw_data", {})
    blog_data = lead.get("blog_data", {})

    tools = profile.get("tools_detected", [])

    # Signal 1: Multiple competitors detected = evaluating alternatives
    if len(tools) >= 2:
        signals.append(f"Using multiple tools ({', '.join(tools)}) — may be evaluating")

    # Signal 2: Hiring for roles that suggest tool migration
    if raw.get("hiring_devops"):
        description = raw.get("description", "").lower()
        migration_keywords = [
            "migration", "migrating", "replacing", "transition",
            "evaluate", "evaluating", "new monitoring", "observability platform",
        ]
        if any(kw in description for kw in migration_keywords):
            signals.append("Job posting suggests tool migration")

    # Signal 3: Blog posts about switching/evaluating tools
    if blog_data.get("has_observability_posts"):
        post_titles = blog_data.get("post_titles", [])
        for title in post_titles:
            title_lower = title.lower()
            if any(kw in title_lower for kw in ["switch", "migrat", "replac", "evaluat", "compar"]):
                signals.append(f"Blog post: '{title}' suggests evaluation")
                break

    # Signal 4: Using expensive tool + recent funding might mean re-evaluation
    expensive_tools = ["Datadog", "New Relic", "Dynatrace", "AppDynamics", "Splunk"]
    if any(t in expensive_tools for t in tools) and raw.get("recent_funding"):
        signals.append("Funded company on expensive tool — may re-evaluate spend")

    # Signal 5: Open-source tool usage alongside a paid tool
    oss_tools = ["Grafana", "Prometheus", "ELK", "Zabbix", "CubeAPM"]
    paid_tools = [t for t in tools if t not in oss_tools]
    oss_used = [t for t in tools if t in oss_tools]
    if paid_tools and oss_used:
        signals.append(f"Mixing paid ({', '.join(paid_tools)}) and OSS ({', '.join(oss_used)}) — fragmented stack")

    return signals


def predict_all(leads):
    """
    Add renewal predictions and churn signals to all leads.
    """
    logger.info("Predicting renewal windows for %d leads...", len(leads))
    for lead in leads:
        try:
            lead["renewal_window"] = estimate_renewal_window(lead)
            lead["churn_signals"] = detect_churn_signals(lead)
        except Exception as exc:
            logger.error("Error predicting renewal for %s: %s", lead.get("company_name"), exc)
            lead["renewal_window"] = "Unknown"
            lead["churn_signals"] = []
    return leads


def _date_to_quarter(dt):
    """Convert a datetime to a quarter string like 'Q2 2027'."""
    quarter = (dt.month - 1) // 3 + 1
    return f"Q{quarter} {dt.year}"
