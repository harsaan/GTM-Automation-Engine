# GTM Engine

### Open-Source Go-To-Market Automation for Observability Platforms

A lean Python pipeline that automates competitor research, lead discovery, tech-stack detection, lead scoring, and outbound list generation — all running locally.

---

## What It Does

```
Discover companies  →  Detect their tech stack  →  Score ICP fit  →  Predict renewals  →  Push to PostgreSQL
```

- **Discovers** potential target companies from YC Directory, GitHub, Indeed, and G2
- **Detects** their observability tools, infrastructure, and monitoring stack
- **Scores** each lead (0-100) based on firmographic, technical, and intent signals
- **Predicts** competitor contract renewal windows and churn signals
- **Outputs** qualified leads to PostgreSQL (with UPSERT deduplication) or JSON

---

## Target Market

| Attribute | Details |
|---|---|
| **Product** | Full-stack observability platform (APM, RUM, Infra, K8s, Log, DB, Synthetic Monitoring) |
| **Regions** | India, United States |
| **Segments** | Startups, Mid-Market SaaS, Enterprise |
| **Buyers** | CTOs, VP Engineering, Head of DevOps, SRE Managers, Head of Engineering |

## Competitors Tracked (21)

Datadog, New Relic, Dynatrace, Splunk, AppDynamics, Coralogix, Last9, Instana, Zabbix, CubeAPM, ELK, AWS CloudWatch, GCP Cloud Monitoring, Sumologic, Azure Application Insights, ThousandEyes, SolarWinds, Groundcover, Grafana, Prometheus, Elastic

---

## Architecture

```
scraper.py → competitor.py → scoring.py → renewal.py → db.py
     ↑                                                    │
     └──────────── config.py ──── main.py (orchestrator) ──┘
```

| Module | Role |
|---|---|
| `config.py` | All settings — competitors, fingerprints, scoring weights, API keys, DB config |
| `scraper.py` | Multi-source lead discovery (YC Directory, GitHub, Indeed, G2) |
| `competitor.py` | Tech-stack & competitor tool detection (HTML, text, GitHub repos, BuiltWith API) |
| `scoring.py` | Weighted lead scoring model (0–100) with tier classification & outreach angles |
| `renewal.py` | Contract renewal window prediction & churn signal detection |
| `db.py` | PostgreSQL integration — UPSERT, auto-schema, indexes, CRUD operations |
| `main.py` | CLI orchestrator with scheduling, progress bars, JSON fallback |

---

## Quick Start

### 1. Clone & Install

```bash
git clone <repo-url> gtm_engine
cd gtm_engine
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

### 2. Dry Run (No DB Needed)

```bash
python main.py --dry-run
```

### 3. Run with PostgreSQL

```bash
# Create the database
createdb gtm_engine

# Run full pipeline
python main.py --run
```

The table schema is created automatically on first run.

---

## Configuration

All configuration is via **environment variables** (with sensible defaults in `config.py`):

### PostgreSQL
```bash
export PG_HOST=localhost
export PG_PORT=5432
export PG_DATABASE=gtm_engine
export PG_USER=postgres
export PG_PASSWORD=postgres
```

### GitHub Token (Recommended)
Get 5000 API requests/hr instead of 60 (free token, no special scopes needed):
```bash
export GITHUB_TOKEN=ghp_your_token_here
```

### BuiltWith API
Pre-configured. Override with:
```bash
export BUILTWITH_API_KEY=your_key_here
```

---

## CLI Reference

```bash
# Full pipeline → PostgreSQL
python main.py --run

# Full pipeline → console output (no DB)
python main.py --dry-run

# Only specific sources
python main.py --dry-run --source yc
python main.py --dry-run --source github
python main.py --dry-run --source yc github

# Run on a recurring 24-hour schedule
python main.py --schedule

# Verbose/debug mode
python main.py --dry-run -v

# Show help
python main.py --help
```

---

## Database Schema

```sql
CREATE TABLE leads (
    id                  SERIAL PRIMARY KEY,
    company_name        VARCHAR(255) NOT NULL,
    website             VARCHAR(500),
    region              VARCHAR(100),
    industry            VARCHAR(100),
    headcount_est       INTEGER,
    competitor_tool     TEXT,
    kubernetes          BOOLEAN,
    apm                 BOOLEAN,
    rum                 BOOLEAN,
    database_monitoring BOOLEAN,
    infra_monitoring    BOOLEAN,
    log_monitoring      BOOLEAN,
    hiring_devops       BOOLEAN,
    recent_funding      BOOLEAN,
    lead_score          INTEGER,
    lead_tier           VARCHAR(10),
    renewal_window      VARCHAR(50),
    outreach_angle      TEXT,
    source              VARCHAR(255),
    first_seen          DATE,
    last_updated        DATE,
    UNIQUE(company_name, website)
);
```

Indexes on `lead_score` (DESC) and `lead_tier` for fast dashboard queries.

---

## Scoring Model

Leads are scored 0–100 using a weighted model:

| Category | Max Pts | Signals |
|---|---|---|
| **Firmographic** | 30 | Region match (10), company size (10), industry fit (10) |
| **Technical** | 40 | Kubernetes (10), cloud infra (5), microservices (5), competitor tool (15), monitoring gaps (5) |
| **Intent** | 30 | Hiring DevOps/SRE (10), recent funding (5), scaling signals (5), blog/docs activity (5), multi-tool churn (5) |

### Tier Classification

| Tier | Score Range | Action |
|---|---|---|
| **Hot** | 70–100 | Immediate outreach |
| **Warm** | 40–69 | Nurture sequence |
| **Cold** | 0–39 | Monitor for signals |

---

## Data Sources

| Source | What It Finds | Rate Limit |
|---|---|---|
| **YC Directory** | YC-backed startups with metadata | Public API, no limit |
| **GitHub** | Orgs working on k8s/observability/APM/OpenTelemetry | 60/hr (or 5000/hr with token) |
| **Indeed** | Companies hiring DevOps/SRE roles | Anti-bot protected |
| **G2** | Companies reviewing competitor tools | Anti-bot protected |
| **BuiltWith API** | Tech stack detection from website headers/scripts | API key required |

---

## Testing

```bash
# Run all 42 tests
python -m pytest tests/ -v

# Run specific test module
python -m pytest tests/test_scoring.py -v
python -m pytest tests/test_competitor.py -v
python -m pytest tests/test_renewal.py -v
```

---

## Project Structure

```
gtm_engine/
├── config.py           # Central configuration
├── scraper.py          # Lead discovery from multiple sources
├── competitor.py       # Tech-stack & competitor detection
├── scoring.py          # Lead scoring model (0-100)
├── renewal.py          # Renewal prediction & churn signals
├── db.py               # PostgreSQL integration (UPSERT)
├── main.py             # CLI orchestrator & scheduler
├── requirements.txt    # Python dependencies
├── creds.json          # (optional) Google API credentials
├── tests/
│   ├── test_scoring.py
│   ├── test_competitor.py
│   └── test_renewal.py
└── README.md
```

---

## Resilience Features

- **Polite scraping** — random delays between requests, User-Agent rotation
- **BuiltWith circuit breaker** — auto-skips after 3 consecutive API failures
- **GitHub rate-limit handling** — graceful degradation when limit is hit
- **UPSERT deduplication** — re-running the pipeline updates existing leads, never duplicates
- **JSON fallback** — if PostgreSQL is unavailable, results save to a local JSON file
- **Safe console output** — handles Unicode/emoji on Windows without crashing

---

## Future Enhancements

- LinkedIn Sales Navigator API integration
- Apollo.io / Hunter.io email enrichment
- Slack/email alerts for Hot leads
- Web dashboard for lead management
- Multi-threaded enrichment for faster pipeline runs
- Custom scoring weight presets per market segment

---

## License

Open source. Use freely.
