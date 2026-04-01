"""
GTM Engine — Lead Scoring
Weighted scoring model (0–100) for observability platform ICP fit.
"""

import logging

import config

logger = logging.getLogger(__name__)


def score_lead(lead):
    """
    Score a single lead based on firmographic, technical, and intent signals.
    Returns an int score (0–100) and a breakdown dict.
    """
    w = config.SCORING_WEIGHTS
    profile = lead.get("competitor_profile", {})
    raw = lead.get("raw_data", {})
    website_data = lead.get("website_data", {})
    breakdown = {}
    total = 0

    # ── Firmographic Signals (max 30) ────────────────────────────────────

    # Region match
    region = lead.get("region") or website_data.get("region") or ""
    if region:
        for target in config.TARGET_REGIONS:
            if target.lower() in region.lower():
                breakdown["region_match"] = w["region_match"]
                total += w["region_match"]
                break

    # Company size
    headcount = lead.get("headcount_est") or website_data.get("headcount_est")
    if headcount is None:
        headcount = raw.get("team_size", 0)
    if headcount:
        if 50 <= headcount <= 500:
            breakdown["company_size"] = w["company_size_ideal"]
            total += w["company_size_ideal"]
        elif headcount > 500:
            breakdown["company_size"] = w["company_size_large"]
            total += w["company_size_large"]
        elif headcount > 0:
            breakdown["company_size"] = w["company_size_small"]
            total += w["company_size_small"]

    # Industry fit
    industry = lead.get("industry") or ""
    raw_industries = raw.get("industries", [])
    combined_industry = (industry + " " + " ".join(raw_industries) + " " + raw.get("description", "")).lower()
    for target_ind in config.TARGET_INDUSTRIES:
        if target_ind.lower() in combined_industry:
            breakdown["industry_fit"] = w["industry_fit"]
            total += w["industry_fit"]
            lead["industry"] = lead.get("industry") or target_ind  # Set first match
            break

    # ── Technical Signals (max 40) ───────────────────────────────────────

    # Kubernetes
    if profile.get("kubernetes"):
        breakdown["kubernetes_usage"] = w["kubernetes_usage"]
        total += w["kubernetes_usage"]

    # Cloud infrastructure
    if profile.get("cloud_provider"):
        breakdown["cloud_infra"] = w["cloud_infra"]
        total += w["cloud_infra"]

    # Microservices
    if profile.get("microservices_signals"):
        breakdown["microservices"] = w["microservices"]
        total += w["microservices"]

    # Competitor tool detected
    tools = profile.get("tools_detected", [])
    if tools:
        breakdown["competitor_tool_detected"] = w["competitor_tool_detected"]
        total += w["competitor_tool_detected"]
        breakdown["competitor_tools"] = tools

    # Multiple monitoring capabilities
    caps = profile.get("capabilities", {})
    num_caps = sum(1 for v in caps.values() if v)
    if num_caps >= 2:
        breakdown["multiple_monitoring_needs"] = w["multiple_monitoring_needs"]
        total += w["multiple_monitoring_needs"]

    # ── Intent Signals (max 30) ──────────────────────────────────────────

    # Hiring DevOps / SRE
    if raw.get("hiring_devops"):
        breakdown["hiring_devops_sre"] = w["hiring_devops_sre"]
        total += w["hiring_devops_sre"]

    # Recent funding
    if raw.get("recent_funding") or raw.get("status") == "Active":
        # YC Active status implies recent investment
        if raw.get("recent_funding"):
            breakdown["recent_funding"] = w["recent_funding"]
            total += w["recent_funding"]
        elif raw.get("status") == "Active":
            breakdown["recent_funding"] = w["recent_funding"] // 2  # Half weight for YC Active
            total += w["recent_funding"] // 2

    # Scaling mentions
    blog_data = lead.get("blog_data", {})
    scaling_keywords = ["scaling", "scale", "growth", "traffic", "load"]
    page_text = website_data.get("page_text", "") + " " + raw.get("description", "")
    if any(kw in page_text.lower() for kw in scaling_keywords):
        breakdown["scaling_mentions"] = w["scaling_mentions"]
        total += w["scaling_mentions"]

    # Observability blog posts
    if blog_data.get("has_observability_posts"):
        breakdown["observability_blog_posts"] = w["observability_blog_posts"]
        total += w["observability_blog_posts"]

    # Cap at 100
    total = min(total, 100)

    return total, breakdown


def classify_lead(score):
    """Classify a lead into a tier based on score."""
    if score >= config.LEAD_TIER_HOT:
        return "Hot"
    elif score >= config.LEAD_TIER_WARM:
        return "Warm"
    else:
        return "Cold"


def recommend_outreach_angle(lead, score_breakdown):
    """
    Generate a recommended outreach angle based on detected signals.
    Returns a short, actionable string for the sales team.
    """
    parts = []
    profile = lead.get("competitor_profile", {})
    tools = profile.get("tools_detected", [])

    # Competitor-based angle
    if tools:
        primary_tool = tools[0]
        parts.append(f"Currently using {primary_tool}")

        # Cost angle for expensive tools
        expensive_tools = ["Datadog", "New Relic", "Dynatrace", "AppDynamics", "Splunk"]
        if primary_tool in expensive_tools:
            parts.append("pitch cost savings")

    # Kubernetes angle
    if profile.get("kubernetes"):
        parts.append("K8s-native monitoring")

    # Hiring angle
    if lead.get("raw_data", {}).get("hiring_devops"):
        parts.append("scaling DevOps team")

    # Funding angle
    if "recent_funding" in score_breakdown:
        parts.append("recently funded — budget available")

    # Multi-monitoring angle
    caps = profile.get("capabilities", {})
    active_caps = [k for k, v in caps.items() if v]
    if len(active_caps) >= 3:
        parts.append(f"needs unified platform ({len(active_caps)} monitoring types)")

    # Open-source migration angle
    oss_tools = ["Grafana", "Prometheus", "ELK", "Zabbix"]
    if any(t in oss_tools for t in tools):
        parts.append("likely outgrowing OSS stack — pitch managed platform")

    if not parts:
        parts.append("General observability pitch — explore monitoring needs")

    return " | ".join(parts)


def score_all(leads):
    """
    Score all leads and add score, tier, and outreach angle to each lead.
    """
    logger.info("Scoring %d leads...", len(leads))
    for lead in leads:
        score, breakdown = score_lead(lead)
        lead["lead_score"] = score
        lead["lead_tier"] = classify_lead(score)
        lead["score_breakdown"] = breakdown
        lead["outreach_angle"] = recommend_outreach_angle(lead, breakdown)

    # Sort by score descending
    leads.sort(key=lambda x: x.get("lead_score", 0), reverse=True)

    hot = sum(1 for l in leads if l["lead_tier"] == "Hot")
    warm = sum(1 for l in leads if l["lead_tier"] == "Warm")
    cold = sum(1 for l in leads if l["lead_tier"] == "Cold")
    logger.info("Scoring complete: %d Hot, %d Warm, %d Cold", hot, warm, cold)

    return leads
