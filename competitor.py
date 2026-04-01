"""
GTM Engine — Competitor & Tech-Stack Detection
Detects observability tools, infrastructure, and monitoring capabilities
from company websites, job postings, and GitHub repos.
"""

import re
import logging

import requests
from bs4 import BeautifulSoup

import config

logger = logging.getLogger(__name__)

# Circuit breaker for BuiltWith API — skip after N consecutive failures
_builtwith_failures = 0
_BUILTWITH_MAX_FAILURES = 3


# ─── Shared ──────────────────────────────────────────────────────────────────

def _session():
    s = requests.Session()
    s.headers.update({"User-Agent": config.USER_AGENT})
    return s


def _safe_get(session, url, **kwargs):
    try:
        import time, random
        time.sleep(random.uniform(*config.REQUEST_DELAY))
        resp = session.get(url, timeout=config.REQUEST_TIMEOUT, **kwargs)
        resp.raise_for_status()
        return resp
    except requests.RequestException as exc:
        logger.warning("Request failed for %s: %s", url, exc)
        return None


# ─── Main Profile Builder ───────────────────────────────────────────────────

def build_competitor_profile(lead):
    """
    Build a CompetitorProfile for a lead by combining multiple detection signals.
    Returns an enriched dict with tech stack and monitoring capability info.
    """
    website = lead.get("website", "")
    raw = lead.get("raw_data", {})

    profile = {
        "tools_detected": [],
        "kubernetes": False,
        "cloud_provider": None,
        "microservices_signals": False,
        "docker": False,
        "capabilities": {
            "APM": False,
            "RUM": False,
            "Database Monitoring": False,
            "Infra Monitoring": False,
            "Log Monitoring": False,
            "Kubernetes Monitoring": False,
            "Synthetic Monitoring": False,
        },
    }

    # 1. Website HTML analysis (skip YC/internal profile URLs)
    if website and not any(skip in website for skip in ["ycombinator.com", "github.com"]):
        web_signals = detect_tech_stack(website)
        _merge_profile(profile, web_signals)

    # 2. Job posting text analysis
    if raw.get("job_text"):
        job_signals = detect_from_text(raw["job_text"])
        _merge_profile(profile, job_signals)

    # 3. GitHub org analysis
    if raw.get("github_org"):
        gh_signals = detect_from_github(raw["github_org"])
        _merge_profile(profile, gh_signals)

    # 4. BuiltWith API (if API key available and circuit breaker not tripped)
    global _builtwith_failures
    if website and config.BUILTWITH_API_KEY and _builtwith_failures < _BUILTWITH_MAX_FAILURES:
        if not any(skip in website for skip in ["ycombinator.com", "github.com"]):
            bw_signals = check_builtwith(website)
            _merge_profile(profile, bw_signals)

    # 5. Already-known competitor from source data
    if raw.get("competitor_reviewed"):
        comp = raw["competitor_reviewed"]
        if comp not in profile["tools_detected"]:
            profile["tools_detected"].append(comp)

    # Deduplicate tools
    profile["tools_detected"] = list(set(profile["tools_detected"]))

    return profile


def _merge_profile(base, new):
    """Merge detected signals into the base profile."""
    for tool in new.get("tools_detected", []):
        if tool not in base["tools_detected"]:
            base["tools_detected"].append(tool)

    base["kubernetes"] = base["kubernetes"] or new.get("kubernetes", False)
    base["microservices_signals"] = base["microservices_signals"] or new.get("microservices_signals", False)
    base["docker"] = base["docker"] or new.get("docker", False)

    if new.get("cloud_provider") and not base["cloud_provider"]:
        base["cloud_provider"] = new["cloud_provider"]

    for cap in base["capabilities"]:
        base["capabilities"][cap] = base["capabilities"][cap] or new.get("capabilities", {}).get(cap, False)


# ─── Website HTML Detection ─────────────────────────────────────────────────

def detect_tech_stack(website_url):
    """
    Scan a website's HTML for known competitor fingerprints, tech signals,
    and monitoring capability keywords.
    """
    signals = _empty_signals()
    session = _session()
    resp = _safe_get(session, website_url)
    if resp is None:
        return signals

    html = resp.text.lower()
    soup = BeautifulSoup(html, "lxml")
    full_text = soup.get_text(" ", strip=True).lower()

    # Detect competitor tools from script tags, inline JS, meta tags
    _detect_competitors_in_html(html, signals)

    # Detect tech stack
    _detect_tech_keywords(full_text, signals)

    # Detect monitoring capabilities
    _detect_capabilities(full_text, signals)

    return signals


def _detect_competitors_in_html(html, signals):
    """Check HTML source for competitor fingerprints."""
    for competitor, fingerprints in config.COMPETITOR_FINGERPRINTS.items():
        for fp in fingerprints:
            if fp.lower() in html:
                if competitor not in signals["tools_detected"]:
                    signals["tools_detected"].append(competitor)
                break


def _detect_tech_keywords(text, signals):
    """Check page text for tech stack keywords."""
    for kw in config.TECH_KEYWORDS["kubernetes"]:
        if kw in text:
            signals["kubernetes"] = True
            break

    for kw in config.TECH_KEYWORDS["cloud"]:
        if kw in text:
            if "aws" in kw or "amazon" in kw:
                signals["cloud_provider"] = "AWS"
            elif "gcp" in kw or "google cloud" in kw:
                signals["cloud_provider"] = "GCP"
            elif "azure" in kw:
                signals["cloud_provider"] = "Azure"
            else:
                signals["cloud_provider"] = signals["cloud_provider"] or "Cloud"
            break

    for kw in config.TECH_KEYWORDS["microservices"]:
        if kw in text:
            signals["microservices_signals"] = True
            break

    for kw in config.TECH_KEYWORDS["docker"]:
        if kw in text:
            signals["docker"] = True
            break


def _detect_capabilities(text, signals):
    """Check text for monitoring capability keywords."""
    for cap, keywords in config.MONITORING_CAPABILITIES.items():
        for kw in keywords:
            if kw in text:
                signals["capabilities"][cap] = True
                break


# ─── Free-Text Detection (job posts, blog content) ──────────────────────────

def detect_from_text(text):
    """Detect tech stack and competitor tools from arbitrary text (job posts, blogs)."""
    signals = _empty_signals()
    text_lower = text.lower()

    _detect_competitors_in_text(text_lower, signals)
    _detect_tech_keywords(text_lower, signals)
    _detect_capabilities(text_lower, signals)

    return signals


def _detect_competitors_in_text(text, signals):
    """Check text content for competitor names and fingerprints."""
    for competitor, fingerprints in config.COMPETITOR_FINGERPRINTS.items():
        # Check the competitor name itself
        if competitor.lower() in text:
            if competitor not in signals["tools_detected"]:
                signals["tools_detected"].append(competitor)
            continue
        # Check fingerprints
        for fp in fingerprints:
            if fp.lower() in text:
                if competitor not in signals["tools_detected"]:
                    signals["tools_detected"].append(competitor)
                break


# ─── GitHub Org Detection ───────────────────────────────────────────────────

def detect_from_github(org_name):
    """
    Check a GitHub org's public repos for config files that reveal tech stack.
    Looks for: docker-compose, k8s configs, monitoring tool configs.
    """
    signals = _empty_signals()
    session = _session()

    url = f"https://api.github.com/orgs/{org_name}/repos?per_page=30&sort=updated"
    resp = _safe_get(session, url)
    if resp is None:
        return signals

    try:
        repos = resp.json()
    except Exception:
        return signals

    if not isinstance(repos, list):
        return signals

    config_files_to_check = [
        "docker-compose.yml",
        "docker-compose.yaml",
        "Dockerfile",
        "kubernetes/",
        "k8s/",
        "helm/",
        "datadog.yaml",
        "newrelic.yml",
        "prometheus.yml",
        "grafana/",
        "elastic-apm-node.js",
    ]

    for repo in repos[:10]:  # Check top 10 most recently updated repos
        repo_name = repo.get("full_name", "")
        if not repo_name:
            continue

        # Check repo description and topics
        desc = (repo.get("description") or "").lower()
        topics = repo.get("topics", [])
        all_text = desc + " " + " ".join(topics)

        text_signals = detect_from_text(all_text)
        _merge_profile(signals, text_signals)

        # Check for known config files in the repo root
        contents_url = f"https://api.github.com/repos/{repo_name}/contents/"
        contents_resp = _safe_get(session, contents_url)
        if contents_resp is None:
            continue

        try:
            files = contents_resp.json()
        except Exception:
            continue

        if not isinstance(files, list):
            continue

        file_names = [f.get("name", "").lower() for f in files]

        if any("docker" in fn for fn in file_names):
            signals["docker"] = True
        if any(fn in ("kubernetes", "k8s", "helm") for fn in file_names):
            signals["kubernetes"] = True
        if any("datadog" in fn for fn in file_names):
            if "Datadog" not in signals["tools_detected"]:
                signals["tools_detected"].append("Datadog")
        if any("newrelic" in fn for fn in file_names):
            if "New Relic" not in signals["tools_detected"]:
                signals["tools_detected"].append("New Relic")
        if any("prometheus" in fn for fn in file_names):
            if "Prometheus" not in signals["tools_detected"]:
                signals["tools_detected"].append("Prometheus")
        if any("grafana" in fn for fn in file_names):
            if "Grafana" not in signals["tools_detected"]:
                signals["tools_detected"].append("Grafana")

    return signals


# ─── BuiltWith API ───────────────────────────────────────────────────────────

def check_builtwith(website_url):
    """
    Query the BuiltWith API for tech stack data.
    Requires a valid API key in config.BUILTWITH_API_KEY.
    """
    signals = _empty_signals()

    if not config.BUILTWITH_API_KEY:
        return signals

    from urllib.parse import urlparse
    domain = urlparse(website_url).netloc or website_url
    domain = domain.replace("www.", "")

    api_url = config.BUILTWITH_API_URL
    params = {
        "KEY": config.BUILTWITH_API_KEY,
        "LOOKUP": domain,
    }

    session = _session()
    resp = _safe_get(session, api_url, params=params)
    if resp is None:
        global _builtwith_failures
        _builtwith_failures += 1
        if _builtwith_failures >= _BUILTWITH_MAX_FAILURES:
            logger.warning("BuiltWith circuit breaker tripped after %d failures — skipping future calls", _builtwith_failures)
        return signals

    # Reset failure counter on success
    _builtwith_failures = 0

    try:
        data = resp.json()
    except Exception:
        return signals

    # Parse BuiltWith response for known technologies
    results = data.get("Results", [])
    for result in results:
        paths = result.get("Result", {}).get("Paths", [])
        for path in paths:
            technologies = path.get("Technologies", [])
            for tech in technologies:
                tech_name = tech.get("Name", "").lower()
                tech_tag = tech.get("Tag", "").lower()

                # Map BuiltWith tech names to our competitor list
                for competitor, fingerprints in config.COMPETITOR_FINGERPRINTS.items():
                    for fp in fingerprints:
                        if fp.lower() in tech_name or fp.lower() in tech_tag:
                            if competitor not in signals["tools_detected"]:
                                signals["tools_detected"].append(competitor)
                            break

                # Detect infrastructure signals
                if any(kw in tech_name for kw in ["kubernetes", "k8s"]):
                    signals["kubernetes"] = True
                if any(kw in tech_name for kw in ["docker", "container"]):
                    signals["docker"] = True
                if any(kw in tech_name for kw in ["amazon", "aws"]):
                    signals["cloud_provider"] = "AWS"
                if any(kw in tech_name for kw in ["google cloud", "gcp"]):
                    signals["cloud_provider"] = "GCP"
                if "azure" in tech_name:
                    signals["cloud_provider"] = "Azure"

    logger.info("BuiltWith detected %d tools for %s", len(signals["tools_detected"]), domain)
    return signals


# ─── Enrich All Leads ────────────────────────────────────────────────────────

def enrich_all(leads, progress_callback=None):
    """
    Enrich a list of leads with competitor/tech-stack profiles.
    Returns the leads with an added 'competitor_profile' field.
    """
    logger.info("Enriching %d leads with competitor data...", len(leads))
    for i, lead in enumerate(leads):
        try:
            profile = build_competitor_profile(lead)
            lead["competitor_profile"] = profile
        except Exception as exc:
            logger.error("Error enriching %s: %s", lead.get("company_name"), exc)
            lead["competitor_profile"] = _empty_signals()

        if progress_callback:
            progress_callback(i + 1, len(leads))

    return leads


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _empty_signals():
    """Return a blank signals dict."""
    return {
        "tools_detected": [],
        "kubernetes": False,
        "cloud_provider": None,
        "microservices_signals": False,
        "docker": False,
        "capabilities": {
            "APM": False,
            "RUM": False,
            "Database Monitoring": False,
            "Infra Monitoring": False,
            "Log Monitoring": False,
            "Kubernetes Monitoring": False,
            "Synthetic Monitoring": False,
        },
    }
