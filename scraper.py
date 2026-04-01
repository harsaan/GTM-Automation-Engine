"""
GTM Engine — Scraper
Multi-source lead discovery module.
Discovers potential target companies from public, freely accessible sources.
"""

import re
import time
import random
import logging
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
import pandas as pd

import config

logger = logging.getLogger(__name__)

# ─── Shared Helpers ──────────────────────────────────────────────────────────

def _session():
    """Return a requests session with default headers."""
    s = requests.Session()
    s.headers.update({
        "User-Agent": config.USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    })
    return s


def _polite_delay():
    """Random sleep between requests to avoid hammering servers."""
    lo, hi = config.REQUEST_DELAY
    time.sleep(random.uniform(lo, hi))


def _safe_get(session, url, **kwargs):
    """GET with timeout, error handling, and polite delay."""
    _polite_delay()
    try:
        resp = session.get(url, timeout=config.REQUEST_TIMEOUT, **kwargs)
        resp.raise_for_status()
        return resp
    except requests.RequestException as exc:
        logger.warning("Request failed for %s: %s", url, exc)
        return None


def _normalize_company(name):
    """Basic company name normalization."""
    return re.sub(r"\s+", " ", name).strip().title()


def _make_lead(company_name, website, source, raw_data=None):
    """Return a standardized lead dict."""
    return {
        "company_name": _normalize_company(company_name),
        "website": website.rstrip("/") if website else "",
        "source": source,
        "raw_data": raw_data or {},
    }


# ─── YC Directory ────────────────────────────────────────────────────────────

def discover_yc_companies(max_results=None):
    """
    Scrape the public Y Combinator company directory.
    Returns a list of lead dicts.
    """
    max_results = max_results or config.MAX_LEADS_PER_SOURCE
    leads = []
    session = _session()
    base_url = "https://www.ycombinator.com/companies"

    logger.info("Discovering companies from YC directory...")

    # YC directory renders via JS, but the API endpoint is accessible
    api_url = "https://yc-oss.github.io/api/companies/all.json"
    resp = _safe_get(session, api_url)
    if resp is None:
        # Fallback: try a simpler scrape
        logger.warning("YC API fallback — trying HTML scrape")
        return _discover_yc_html(session, max_results)

    try:
        companies = resp.json()
    except Exception:
        logger.warning("Failed to parse YC JSON")
        return leads

    for co in companies[:max_results]:
        name = co.get("name", "")
        # Prefer the actual company website over YC profile URL
        website = co.get("website") or co.get("url") or ""
        # Skip ycombinator.com URLs — those are profile pages, not company sites
        if "ycombinator.com" in website:
            website = ""
        description = co.get("one_liner") or co.get("description") or ""
        batch = co.get("batch", "")
        industry = co.get("industries", [])

        # Filter: keep only potentially relevant companies
        raw = {
            "description": description,
            "batch": batch,
            "industries": industry,
            "team_size": co.get("team_size", 0),
            "status": co.get("status", ""),
        }
        leads.append(_make_lead(name, website, "YC Directory", raw))

    logger.info("Discovered %d companies from YC directory", len(leads))
    return leads


def _discover_yc_html(session, max_results):
    """Fallback HTML scraper for YC directory."""
    leads = []
    resp = _safe_get(session, "https://www.ycombinator.com/companies")
    if resp is None:
        return leads
    soup = BeautifulSoup(resp.text, "lxml")
    for card in soup.select("a[class*='company']")[:max_results]:
        name = card.get_text(strip=True)
        href = card.get("href", "")
        if name:
            leads.append(_make_lead(name, urljoin("https://www.ycombinator.com", href), "YC Directory"))
    return leads


# ─── GitHub Trending / Topic Search ─────────────────────────────────────────

def discover_github_orgs(topics=None, max_results=None):
    """
    Use the GitHub Search API to find organizations working with
    observability / Kubernetes topics.
    Set GITHUB_TOKEN env var for 5000 req/hr (vs 60 unauthenticated).
    """
    max_results = max_results or config.MAX_LEADS_PER_SOURCE
    topics = topics or ["kubernetes-monitoring", "observability", "apm", "opentelemetry"]
    leads = []
    session = _session()
    seen_orgs = set()
    rate_limited = False

    # Add GitHub auth token if available
    if config.GITHUB_TOKEN:
        session.headers.update({"Authorization": f"token {config.GITHUB_TOKEN}"})
        logger.info("Using authenticated GitHub API (5000 req/hr)")
    else:
        logger.info("Using unauthenticated GitHub API (60 req/hr) — set GITHUB_TOKEN for better results")

    logger.info("Discovering orgs from GitHub topics: %s", topics)

    for topic in topics:
        if rate_limited:
            break
        url = f"https://api.github.com/search/repositories?q=topic:{topic}&sort=stars&per_page=30"
        resp = _safe_get(session, url)
        if resp is None:
            # Could be rate limited — check remaining quota
            rate_limited = True
            logger.warning("GitHub API request failed for topic '%s' — likely rate limited", topic)
            break

        try:
            items = resp.json().get("items", [])
        except Exception:
            continue

        for repo in items:
            owner = repo.get("owner", {})
            org_login = owner.get("login", "")
            org_type = owner.get("type", "")
            if org_type != "Organization" or org_login in seen_orgs:
                continue
            seen_orgs.add(org_login)

            # Try to get org details (skip if rate limited)
            org_data = {}
            if not rate_limited:
                org_url = f"https://api.github.com/orgs/{org_login}"
                org_resp = _safe_get(session, org_url)
                if org_resp:
                    try:
                        org_data = org_resp.json()
                    except Exception:
                        org_data = {}
                else:
                    # Likely rate limited — still save the org with minimal data
                    rate_limited = True
                    logger.warning("GitHub rate limited — saving remaining orgs with minimal data")

            company = org_data.get("name") or org_login
            website = org_data.get("blog") or org_data.get("html_url", "")

            leads.append(_make_lead(company, website, "GitHub", {
                "github_org": org_login,
                "description": org_data.get("description", ""),
                "public_repos": org_data.get("public_repos", 0),
                "topic": topic,
            }))

            if len(leads) >= max_results:
                break

    logger.info("Discovered %d orgs from GitHub", len(leads))
    return leads


# ─── Job Posting Scraper (Indeed public listings) ────────────────────────────

def discover_job_postings(roles=None, locations=None, max_results=None):
    """
    Scrape Indeed for companies actively hiring DevOps/SRE roles.
    This is a simplified public scraper — Indeed may block heavy scraping.
    """
    max_results = max_results or config.MAX_LEADS_PER_SOURCE
    roles = roles or config.DEVOPS_JOB_KEYWORDS[:3]
    locations = locations or ["India", "United States"]
    leads = []
    session = _session()
    seen = set()

    logger.info("Discovering companies from job postings...")

    for role in roles:
        for location in locations:
            query = role.replace(" ", "+")
            loc = location.replace(" ", "+")
            url = f"https://www.indeed.com/jobs?q={query}&l={loc}&sort=date"
            resp = _safe_get(session, url)
            if resp is None:
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            for card in soup.select("[data-company-name]"):
                company = card.get("data-company-name", "").strip()
                if not company or company in seen:
                    continue
                seen.add(company)
                leads.append(_make_lead(company, "", "Job Posting (Indeed)", {
                    "role_searched": role,
                    "location": location,
                    "hiring_devops": True,
                }))
                if len(leads) >= max_results:
                    break

            # Also try parsing job cards the traditional way
            for card in soup.select(".job_seen_beacon, .jobsearch-ResultsList li"):
                comp_el = card.select_one("[data-testid='company-name'], .companyName")
                if comp_el:
                    company = comp_el.get_text(strip=True)
                    if company and company not in seen:
                        seen.add(company)
                        leads.append(_make_lead(company, "", "Job Posting (Indeed)", {
                            "role_searched": role,
                            "location": location,
                            "hiring_devops": True,
                        }))
                if len(leads) >= max_results:
                    break

    logger.info("Discovered %d companies from job postings", len(leads))
    return leads


# ─── Company Website Metadata ───────────────────────────────────────────────

def scrape_company_website(url):
    """
    Fetch a company's homepage & about page to extract metadata signals.
    Returns a dict with headcount hints, region hints, and page content.
    """
    signals = {
        "headcount_est": None,
        "region": None,
        "description": "",
        "page_text": "",
    }

    if not url:
        return signals

    session = _session()
    resp = _safe_get(session, url)
    if resp is None:
        return signals

    soup = BeautifulSoup(resp.text, "lxml")
    text = soup.get_text(" ", strip=True).lower()
    signals["page_text"] = text[:5000]  # keep first 5k chars for analysis
    signals["description"] = _extract_meta_description(soup)

    # Region detection
    for region in config.TARGET_REGIONS:
        if region.lower() in text:
            signals["region"] = region
            break

    # Headcount heuristic from about/team pages
    headcount_patterns = [
        r"(\d[\d,]*)\+?\s*(?:employees|team members|people|engineers)",
        r"team of\s*(\d[\d,]*)",
    ]
    for pat in headcount_patterns:
        m = re.search(pat, text)
        if m:
            try:
                signals["headcount_est"] = int(m.group(1).replace(",", ""))
            except ValueError:
                pass
            break

    # Try /about page if main page didn't yield much
    if signals["headcount_est"] is None:
        about_url = urljoin(url, "/about")
        about_resp = _safe_get(session, about_url)
        if about_resp:
            about_text = BeautifulSoup(about_resp.text, "lxml").get_text(" ", strip=True).lower()
            for pat in headcount_patterns:
                m = re.search(pat, about_text)
                if m:
                    try:
                        signals["headcount_est"] = int(m.group(1).replace(",", ""))
                    except ValueError:
                        pass
                    break

    return signals


def _extract_meta_description(soup):
    """Extract meta description from a BeautifulSoup object."""
    tag = soup.find("meta", attrs={"name": "description"})
    if tag:
        return tag.get("content", "").strip()
    tag = soup.find("meta", attrs={"property": "og:description"})
    if tag:
        return tag.get("content", "").strip()
    return ""


# ─── Engineering Blog Scanner ───────────────────────────────────────────────

def scrape_engineering_blog(blog_url):
    """
    Scan an engineering blog for observability-related posts.
    Returns a dict with matched keywords and post titles.
    """
    result = {
        "has_observability_posts": False,
        "matched_keywords": [],
        "post_titles": [],
    }

    if not blog_url:
        return result

    session = _session()
    resp = _safe_get(session, blog_url)
    if resp is None:
        return result

    soup = BeautifulSoup(resp.text, "lxml")
    text = soup.get_text(" ", strip=True).lower()

    # Check for observability / monitoring keywords
    obs_keywords = (
        config.TECH_KEYWORDS["observability"] +
        config.TECH_KEYWORDS["kubernetes"] +
        ["scaling", "latency", "alerting", "incident", "sla", "slo", "sli"]
    )
    for kw in obs_keywords:
        if kw in text:
            result["matched_keywords"].append(kw)

    result["has_observability_posts"] = len(result["matched_keywords"]) > 0

    # Try to extract post titles
    for tag in soup.select("h2 a, h3 a, article h2, article h3"):
        title = tag.get_text(strip=True)
        if title and len(title) > 10:
            result["post_titles"].append(title)

    return result


# ─── G2 Review Scraper ──────────────────────────────────────────────────────

def discover_g2_reviews(competitor_slugs=None, max_results=None):
    """
    Scrape G2 for companies/reviewers mentioning competitor tools.
    NOTE: G2's anti-bot is aggressive — this is best-effort.
    """
    max_results = max_results or config.MAX_LEADS_PER_SOURCE
    if competitor_slugs is None:
        competitor_slugs = {
            "Datadog": "datadog",
            "New Relic": "new-relic",
            "Dynatrace": "dynatrace",
            "Splunk": "splunk",
            "AppDynamics": "appdynamics",
        }

    leads = []
    session = _session()

    logger.info("Discovering companies from G2 reviews...")

    for competitor, slug in competitor_slugs.items():
        url = f"https://www.g2.com/products/{slug}/reviews"
        resp = _safe_get(session, url)
        if resp is None:
            continue

        soup = BeautifulSoup(resp.text, "lxml")
        for review in soup.select("[itemprop='review'], .review-card"):
            # Try to extract reviewer company
            company_el = review.select_one(".company-name, [data-company]")
            if company_el:
                company = company_el.get_text(strip=True)
                if company:
                    leads.append(_make_lead(company, "", f"G2 Review ({competitor})", {
                        "competitor_reviewed": competitor,
                    }))
            if len(leads) >= max_results:
                break

    logger.info("Discovered %d companies from G2", len(leads))
    return leads


# ─── Master Discovery Orchestrator ──────────────────────────────────────────

def discover_all(sources=None):
    """
    Run all discovery sources and merge results into a single lead list.
    `sources` can filter to specific sources: ['yc', 'github', 'jobs', 'g2']
    """
    all_leads = []
    run_all = sources is None

    if run_all or "yc" in sources:
        all_leads.extend(discover_yc_companies())

    if run_all or "github" in sources:
        all_leads.extend(discover_github_orgs())

    if run_all or "jobs" in sources:
        all_leads.extend(discover_job_postings())

    if run_all or "g2" in sources:
        all_leads.extend(discover_g2_reviews())

    # Deduplicate by normalized company name
    seen = {}
    deduped = []
    for lead in all_leads:
        key = lead["company_name"].lower()
        if key not in seen:
            seen[key] = lead
            deduped.append(lead)
        else:
            # Merge sources
            existing = seen[key]
            existing["source"] += f", {lead['source']}"
            # Merge raw_data
            for k, v in lead.get("raw_data", {}).items():
                if k not in existing["raw_data"]:
                    existing["raw_data"][k] = v

    logger.info("Total unique leads discovered: %d (from %d raw)", len(deduped), len(all_leads))
    return deduped
