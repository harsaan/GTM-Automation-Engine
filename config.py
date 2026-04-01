"""
GTM Engine — Configuration
Central configuration for the observability platform GTM automation engine.
"""

import os

# ─── PostgreSQL ──────────────────────────────────────────────────────────────
PG_HOST     = os.environ.get("PG_HOST", "localhost")
PG_PORT     = int(os.environ.get("PG_PORT", 5432))
PG_DATABASE = os.environ.get("PG_DATABASE", "gtm_engine")
PG_USER     = os.environ.get("PG_USER", "postgres")
PG_PASSWORD = os.environ.get("PG_PASSWORD", "postgres")

# ─── BuiltWith API ───────────────────────────────────────────────────────────
BUILTWITH_API_KEY = os.environ.get(
    "BUILTWITH_API_KEY",
    "f31a7094-c887-4710-9e4d-d7ccb7412dd2",
)
BUILTWITH_API_URL = "https://api.builtwith.com/v21/api.json"

# ─── GitHub API ──────────────────────────────────────────────────────────────
# Set GITHUB_TOKEN env var to get 5000 req/hr instead of 60
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")

# ─── Target Regions ─────────────────────────────────────────────────────────
TARGET_REGIONS = ["India", "US"]

# ─── Target Industries ──────────────────────────────────────────────────────
TARGET_INDUSTRIES = [
    "SaaS",
    "Fintech",
    "AI",
    "HealthTech",
    "E-commerce",
    "EdTech",
    "MarTech",
]

# ─── Target Buyer Personas ──────────────────────────────────────────────────
TARGET_PERSONAS = [
    "CTO",
    "VP Engineering",
    "Head of DevOps",
    "SRE Manager",
    "Head of Engineering",
]

# ─── Primary Competitors ────────────────────────────────────────────────────
COMPETITORS = [
    "Datadog",
    "New Relic",
    "Groundcover",
    "Dynatrace",
    "Grafana",
    "Prometheus",
    "Elastic",
    "AppDynamics",
    "Splunk",
    "Coralogix",
    "Last9",
    "Instana",
    "Zabbix",
    "CubeAPM",
    "ELK",
    "AWS CloudWatch",
    "GCP Cloud Monitoring",
    "Sumologic",
    "Azure Application Insights",
    "ThousandEyes",
    "SolarWinds",
]

# HTML / JS fingerprints used to detect competitor tools on websites
COMPETITOR_FINGERPRINTS = {
    "Datadog":                  ["dd-rum", "datadoghq.com", "datadog-rum", "dd-agent"],
    "New Relic":                ["newrelic", "nr-data.net", "nreum", "NREUM"],
    "Groundcover":              ["groundcover.com", "groundcover"],
    "Dynatrace":                ["dynatrace", "dynatracelabs", "dtrum", "ruxitagent"],
    "Grafana":                  ["grafana", "grafana-agent"],
    "Prometheus":               ["prometheus", "prom-client", "promtail"],
    "Elastic":                  ["elastic.co", "elasticsearch", "elastic-apm", "apm-rum"],
    "AppDynamics":              ["appdynamics", "appdynamics.com", "adrum"],
    "Splunk":                   ["splunk", "splunkcloud", "splunk-otel", "signalfx"],
    "Coralogix":                ["coralogix", "coralogix.com"],
    "Last9":                    ["last9", "last9.io"],
    "Instana":                  ["instana", "instana.io", "eum.instana"],
    "Zabbix":                   ["zabbix"],
    "CubeAPM":                  ["cubeapm", "cubeapm.com"],
    "ELK":                      ["kibana", "logstash", "elasticsearch", "filebeat"],
    "AWS CloudWatch":           ["cloudwatch", "aws-rum", "aws-xray"],
    "GCP Cloud Monitoring":     ["cloud.google.com/monitoring", "googlecloudmonitoring"],
    "Sumologic":                ["sumologic", "sumologic.com"],
    "Azure Application Insights": ["applicationinsights", "ai.2.min.js", "appinsights"],
    "ThousandEyes":             ["thousandeyes", "thousandeyes.com"],
    "SolarWinds":               ["solarwinds", "solarwinds.com", "appoptics"],
}

# ─── Tech Signals (keywords to scan for in HTML / job posts / blogs) ────────
TECH_KEYWORDS = {
    "kubernetes":     ["kubernetes", "k8s", "kubectl", "helm", "eks", "aks", "gke"],
    "cloud":          ["aws", "amazon web services", "gcp", "google cloud", "azure", "cloud"],
    "microservices":  ["microservices", "micro-services", "service mesh", "istio", "envoy", "grpc"],
    "docker":         ["docker", "container", "containerized"],
    "observability":  ["observability", "monitoring", "apm", "tracing", "opentelemetry", "otel"],
}

# ─── Monitoring Capability Keywords ────────────────────────────────────────
MONITORING_CAPABILITIES = {
    "APM":                  ["apm", "application performance", "tracing", "distributed tracing"],
    "RUM":                  ["rum", "real user monitoring", "frontend monitoring", "web vitals"],
    "Database Monitoring":  ["database monitoring", "db monitoring", "query performance", "slow queries"],
    "Infra Monitoring":     ["infrastructure monitoring", "server monitoring", "host monitoring", "cpu usage"],
    "Log Monitoring":       ["log monitoring", "log management", "logging", "log aggregation", "centralized logging"],
    "Kubernetes Monitoring":["kubernetes monitoring", "k8s monitoring", "container monitoring"],
    "Synthetic Monitoring": ["synthetic monitoring", "uptime monitoring", "health check", "endpoint monitoring"],
}

# ─── Scoring Weights (total = 100) ──────────────────────────────────────────

SCORING_WEIGHTS = {
    # Firmographic signals (max 30)
    "region_match":             10,
    "company_size_ideal":       10,   # 50-500 employees
    "company_size_large":        8,   # 500+
    "company_size_small":        5,   # <50
    "industry_fit":             10,

    # Technical signals (max 40)
    "kubernetes_usage":         10,
    "cloud_infra":               5,
    "microservices":             5,
    "competitor_tool_detected": 15,
    "multiple_monitoring_needs": 5,

    # Intent signals (max 30)
    "hiring_devops_sre":        10,
    "recent_funding":           10,
    "scaling_mentions":          5,
    "observability_blog_posts":  5,
}

# Lead tier thresholds
LEAD_TIER_HOT  = 75
LEAD_TIER_WARM = 50

# ─── Competitor Contract Lengths (years, for renewal estimation) ────────────
COMPETITOR_CONTRACT_YEARS = {
    "Datadog":                      1,
    "New Relic":                    1,
    "Dynatrace":                   2,
    "AppDynamics":                 2,
    "Splunk":                      2,
    "Instana":                     1,
    "Coralogix":                   1,
    "Last9":                       1,
    "Sumologic":                   1,
    "Azure Application Insights":  1,
    "ThousandEyes":                1,
    "SolarWinds":                  2,
    # Open-source / free-tier tools — no contract cycle
    "Grafana":                     0,
    "Prometheus":                  0,
    "Elastic":                     1,
    "ELK":                         0,
    "Zabbix":                      0,
    "CubeAPM":                     1,
    "Groundcover":                 1,
    "AWS CloudWatch":              0,
    "GCP Cloud Monitoring":        0,
}

# ─── Scheduler ──────────────────────────────────────────────────────────────
SCHEDULE_INTERVAL_HOURS = 24   # run pipeline every N hours

# ─── Output Columns (Google Sheets schema) ──────────────────────────────────
SHEET_COLUMNS = [
    "Company Name",
    "Website",
    "Region",
    "Industry",
    "Headcount (Est.)",
    "Competitor Tool",
    "Kubernetes",
    "APM",
    "RUM",
    "Database Monitoring",
    "Infra Monitoring",
    "Log Monitoring",
    "Hiring DevOps",
    "Recent Funding",
    "Lead Score",
    "Lead Tier",
    "Est. Renewal Window",
    "Outreach Angle",
    "Source",
    "First Seen",
    "Last Updated",
]

# ─── Scraping ───────────────────────────────────────────────────────────────
REQUEST_TIMEOUT = 15           # seconds
REQUEST_DELAY   = (1, 3)      # random delay range between requests (polite scraping)
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
MAX_LEADS_PER_SOURCE = 100    # cap per source to avoid overwhelming runs

# ─── DevOps / SRE Job Title Keywords ────────────────────────────────────────
DEVOPS_JOB_KEYWORDS = [
    "devops",
    "site reliability",
    "sre",
    "platform engineer",
    "infrastructure engineer",
    "cloud engineer",
    "observability engineer",
    "monitoring engineer",
]
