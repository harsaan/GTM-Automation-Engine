"""
GTM Engine — PostgreSQL Database Integration
Read/write leads to a PostgreSQL database with full schema management.
"""

import logging
from datetime import datetime

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values
import pandas as pd

import config

logger = logging.getLogger(__name__)


# ─── Schema ──────────────────────────────────────────────────────────────────

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS leads (
    id                  SERIAL PRIMARY KEY,
    company_name        VARCHAR(255) NOT NULL,
    website             VARCHAR(500),
    region              VARCHAR(100),
    industry            VARCHAR(100),
    headcount_est       INTEGER,
    competitor_tool     TEXT,
    kubernetes          BOOLEAN DEFAULT FALSE,
    apm                 BOOLEAN DEFAULT FALSE,
    rum                 BOOLEAN DEFAULT FALSE,
    database_monitoring BOOLEAN DEFAULT FALSE,
    infra_monitoring    BOOLEAN DEFAULT FALSE,
    log_monitoring      BOOLEAN DEFAULT FALSE,
    hiring_devops       BOOLEAN DEFAULT FALSE,
    recent_funding      BOOLEAN DEFAULT FALSE,
    lead_score          INTEGER DEFAULT 0,
    lead_tier           VARCHAR(10) DEFAULT 'Cold',
    renewal_window      VARCHAR(50),
    outreach_angle      TEXT,
    source              VARCHAR(255),
    first_seen          DATE DEFAULT CURRENT_DATE,
    last_updated        DATE DEFAULT CURRENT_DATE,
    UNIQUE(company_name, website)
);

CREATE INDEX IF NOT EXISTS idx_leads_score ON leads(lead_score DESC);
CREATE INDEX IF NOT EXISTS idx_leads_tier ON leads(lead_tier);
CREATE INDEX IF NOT EXISTS idx_leads_company ON leads(company_name);
"""


# ─── Connection ──────────────────────────────────────────────────────────────

def get_connection():
    """Create and return a PostgreSQL connection using config settings."""
    conn = psycopg2.connect(
        host=config.PG_HOST,
        port=config.PG_PORT,
        dbname=config.PG_DATABASE,
        user=config.PG_USER,
        password=config.PG_PASSWORD,
    )
    conn.autocommit = False
    return conn


def initialize_db():
    """Create the leads table and indexes if they don't exist."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(CREATE_TABLE_SQL)
        conn.commit()
        logger.info("Database initialized — leads table ready")
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to initialize DB: %s", exc)
        raise
    finally:
        conn.close()


# ─── Read ────────────────────────────────────────────────────────────────────

def get_existing_leads():
    """Read all existing leads from the database into a DataFrame."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM leads ORDER BY lead_score DESC")
            rows = cur.fetchall()
        if not rows:
            return pd.DataFrame(columns=config.SHEET_COLUMNS)
        return pd.DataFrame(rows)
    finally:
        conn.close()


def get_leads_by_tier(tier):
    """Get leads filtered by tier (Hot, Warm, Cold)."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM leads WHERE lead_tier = %s ORDER BY lead_score DESC",
                (tier,),
            )
            return cur.fetchall()
    finally:
        conn.close()


def get_lead_count():
    """Return total leads and breakdown by tier."""
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    COUNT(*) as total,
                    COUNT(*) FILTER (WHERE lead_tier = 'Hot') as hot,
                    COUNT(*) FILTER (WHERE lead_tier = 'Warm') as warm,
                    COUNT(*) FILTER (WHERE lead_tier = 'Cold') as cold
                FROM leads
            """)
            return cur.fetchone()
    finally:
        conn.close()


# ─── Write ───────────────────────────────────────────────────────────────────

def push_leads(leads, dry_run=False):
    """
    Insert or update leads in the PostgreSQL database.
    Uses UPSERT (ON CONFLICT) to handle deduplication automatically.

    Args:
        leads: list of enriched lead dicts
        dry_run: if True, only returns the DataFrame without writing
    Returns:
        DataFrame of leads that were prepared
    """
    today = datetime.now().strftime("%Y-%m-%d")
    rows = []

    for lead in leads:
        profile = lead.get("competitor_profile", {})
        caps = profile.get("capabilities", {})
        tools = profile.get("tools_detected", [])

        row = (
            lead.get("company_name", ""),
            lead.get("website", ""),
            lead.get("region", "") or lead.get("website_data", {}).get("region", ""),
            lead.get("industry", ""),
            lead.get("headcount_est") or lead.get("website_data", {}).get("headcount_est"),
            ", ".join(tools) if tools else None,
            profile.get("kubernetes", False),
            caps.get("APM", False),
            caps.get("RUM", False),
            caps.get("Database Monitoring", False),
            caps.get("Infra Monitoring", False),
            caps.get("Log Monitoring", False),
            lead.get("raw_data", {}).get("hiring_devops", False),
            lead.get("raw_data", {}).get("recent_funding", False),
            lead.get("lead_score", 0),
            lead.get("lead_tier", "Cold"),
            lead.get("renewal_window", "Unknown"),
            lead.get("outreach_angle", ""),
            lead.get("source", ""),
            today,
            today,
        )
        rows.append(row)

    # Build a DataFrame for display / dry-run
    df = pd.DataFrame(
        [_row_to_dict(r) for r in rows],
        columns=config.SHEET_COLUMNS,
    )

    if dry_run:
        logger.info("DRY RUN — %d leads prepared (not pushed to DB)", len(df))
        return df

    if not rows:
        logger.info("No leads to push")
        return df

    # Upsert into PostgreSQL
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            insert_sql = """
                INSERT INTO leads (
                    company_name, website, region, industry, headcount_est,
                    competitor_tool, kubernetes, apm, rum, database_monitoring,
                    infra_monitoring, log_monitoring, hiring_devops, recent_funding,
                    lead_score, lead_tier, renewal_window, outreach_angle,
                    source, first_seen, last_updated
                ) VALUES %s
                ON CONFLICT (company_name, website) DO UPDATE SET
                    region = EXCLUDED.region,
                    industry = EXCLUDED.industry,
                    headcount_est = COALESCE(EXCLUDED.headcount_est, leads.headcount_est),
                    competitor_tool = EXCLUDED.competitor_tool,
                    kubernetes = EXCLUDED.kubernetes,
                    apm = EXCLUDED.apm,
                    rum = EXCLUDED.rum,
                    database_monitoring = EXCLUDED.database_monitoring,
                    infra_monitoring = EXCLUDED.infra_monitoring,
                    log_monitoring = EXCLUDED.log_monitoring,
                    hiring_devops = EXCLUDED.hiring_devops,
                    recent_funding = EXCLUDED.recent_funding,
                    lead_score = EXCLUDED.lead_score,
                    lead_tier = EXCLUDED.lead_tier,
                    renewal_window = EXCLUDED.renewal_window,
                    outreach_angle = EXCLUDED.outreach_angle,
                    source = EXCLUDED.source,
                    last_updated = EXCLUDED.last_updated
            """
            execute_values(cur, insert_sql, rows)
        conn.commit()
        logger.info("Upserted %d leads into PostgreSQL", len(rows))
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to push leads to DB: %s", exc)
        raise
    finally:
        conn.close()

    return df


# ─── Delete ──────────────────────────────────────────────────────────────────

def delete_cold_leads():
    """Remove all Cold-tier leads from the database."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM leads WHERE lead_tier = 'Cold'")
            count = cur.rowcount
        conn.commit()
        logger.info("Deleted %d Cold leads", count)
        return count
    except Exception as exc:
        conn.rollback()
        logger.error("Failed to delete cold leads: %s", exc)
        raise
    finally:
        conn.close()


# ─── Console Formatting ─────────────────────────────────────────────────────

def format_leads_table(leads):
    """Format leads as a pretty console table for dry-run output."""
    rows = []
    for lead in leads:
        profile = lead.get("competitor_profile", {})
        tools = profile.get("tools_detected", [])
        rows.append({
            "Company":    lead.get("company_name", "")[:30],
            "Score":      lead.get("lead_score", 0),
            "Tier":       lead.get("lead_tier", ""),
            "Competitor": ", ".join(tools)[:25] if tools else "-",
            "K8s":        "Y" if profile.get("kubernetes") else "-",
            "Renewal":    lead.get("renewal_window", "?")[:10],
            "Source":     lead.get("source", "")[:20],
        })
    df = pd.DataFrame(rows)
    return df.to_string(index=False)


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _row_to_dict(row):
    """Convert a tuple row to a dict matching SHEET_COLUMNS."""
    return {
        "Company Name":         row[0],
        "Website":              row[1],
        "Region":               row[2],
        "Industry":             row[3],
        "Headcount (Est.)":     row[4] or "",
        "Competitor Tool":      row[5] or "",
        "Kubernetes":           "Yes" if row[6] else "No",
        "APM":                  "Yes" if row[7] else "No",
        "RUM":                  "Yes" if row[8] else "No",
        "Database Monitoring":  "Yes" if row[9] else "No",
        "Infra Monitoring":     "Yes" if row[10] else "No",
        "Log Monitoring":       "Yes" if row[11] else "No",
        "Hiring DevOps":        "Yes" if row[12] else "No",
        "Recent Funding":       "Yes" if row[13] else "No",
        "Lead Score":           row[14],
        "Lead Tier":            row[15],
        "Est. Renewal Window":  row[16],
        "Outreach Angle":       row[17],
        "Source":               row[18],
        "First Seen":           row[19],
        "Last Updated":         row[20],
    }
