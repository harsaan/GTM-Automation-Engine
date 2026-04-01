"""
GTM Engine — Main Orchestrator
Entry point for the observability platform GTM automation pipeline.

Usage:
    python main.py --run                 Full pipeline (discover → enrich → score → push to PostgreSQL)
    python main.py --dry-run             Full pipeline but print to console (no DB push)
    python main.py --source yc           Run only specific source(s): yc, github, jobs, g2
    python main.py --score-only          Re-score existing leads from a previous run
    python main.py --schedule            Run the pipeline on a recurring schedule
"""

import argparse
import logging
import sys
import json
import os
from datetime import datetime

# ─── Windows UTF-8 Fix ───────────────────────────────────────────────────────
# Windows defaults to cp1252; reconfigure stdout/stderr to UTF-8 so that
# emoji characters in pipeline output don't cause UnicodeEncodeError.
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from tqdm import tqdm

import config
import scraper
import competitor
import scoring
import renewal
import db

# ─── Logging Setup ───────────────────────────────────────────────────────────

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(verbose=False):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format=LOG_FORMAT)
    # Quiet noisy libraries
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("gspread").setLevel(logging.WARNING)
    logging.getLogger("oauth2client").setLevel(logging.WARNING)


# ─── Pipeline ────────────────────────────────────────────────────────────────

def run_pipeline(sources=None, dry_run=False):
    """
    Execute the full GTM pipeline:
    1. Discover leads from configured sources
    2. Enrich with competitor/tech-stack data
    3. Score leads
    4. Predict renewal windows
    5. Push to Google Sheets (or print if dry_run)
    """
    logger = logging.getLogger("pipeline")
    start = datetime.now()
    logger.info("=" * 60)
    logger.info("GTM Engine Pipeline — Started at %s", start.strftime("%Y-%m-%d %H:%M:%S"))
    logger.info("=" * 60)

    # ── Step 1: Discovery ────────────────────────────────────────────────
    logger.info("\n📡 Step 1/5: Discovering leads...")
    raw_leads = scraper.discover_all(sources=sources)
    logger.info("   → Found %d raw leads", len(raw_leads))

    if not raw_leads:
        logger.warning("No leads discovered. Check your network connection and sources.")
        return []

    # ── Step 2: Enrichment ───────────────────────────────────────────────
    logger.info("\n🔍 Step 2/5: Enriching with competitor data...")
    pbar = tqdm(total=len(raw_leads), desc="Enriching", unit="lead")

    def progress_cb(current, total):
        pbar.update(1)

    enriched_leads = competitor.enrich_all(raw_leads, progress_callback=progress_cb)
    pbar.close()

    # Also scrape website metadata for enrichment
    logger.info("   → Scraping website metadata...")
    for lead in tqdm(enriched_leads, desc="Websites", unit="site"):
        website = lead.get("website", "")
        if website and website.startswith("http"):
            try:
                lead["website_data"] = scraper.scrape_company_website(website)
            except Exception as exc:
                logger.debug("Website scrape failed for %s: %s", website, exc)
                lead["website_data"] = {}
        else:
            lead["website_data"] = {}

    # ── Step 3: Scoring ──────────────────────────────────────────────────
    logger.info("\n📊 Step 3/5: Scoring leads...")
    scored_leads = scoring.score_all(enriched_leads)

    # ── Step 4: Renewal Prediction ───────────────────────────────────────
    logger.info("\n📅 Step 4/5: Predicting renewal windows...")
    final_leads = renewal.predict_all(scored_leads)

    # ── Step 5: Output ───────────────────────────────────────────────────
    logger.info("\n📤 Step 5/5: Outputting results...")

    if dry_run:
        _print_results(final_leads)
        _save_json(final_leads)
    else:
        try:
            db.initialize_db()
            new_df = db.push_leads(final_leads)
            logger.info("   → Upserted %d leads into PostgreSQL", len(new_df))
        except Exception as exc:
            logger.error("PostgreSQL push failed: %s", exc)
            logger.info("   → Falling back to local JSON output")
            _save_json(final_leads)

    # ── Summary ──────────────────────────────────────────────────────────
    elapsed = (datetime.now() - start).total_seconds()
    logger.info("\n" + "=" * 60)
    logger.info("Pipeline complete in %.1f seconds", elapsed)
    logger.info("Total leads: %d", len(final_leads))
    logger.info("  Hot:  %d", sum(1 for l in final_leads if l.get("lead_tier") == "Hot"))
    logger.info("  Warm: %d", sum(1 for l in final_leads if l.get("lead_tier") == "Warm"))
    logger.info("  Cold: %d", sum(1 for l in final_leads if l.get("lead_tier") == "Cold"))
    logger.info("=" * 60)

    return final_leads


def _safe_print(text):
    """Print text safely on Windows by replacing un-encodable characters."""
    try:
        print(text)
    except UnicodeEncodeError:
        # Fallback: encode to ASCII, replacing anything the console can't handle
        safe = str(text).encode("ascii", errors="replace").decode("ascii")
        print(safe)


def _print_results(leads):
    """Pretty-print results to console."""
    logger = logging.getLogger("pipeline")
    table = db.format_leads_table(leads)
    _safe_print("\n" + "=" * 80)
    _safe_print("  GTM ENGINE -- LEAD REPORT")
    _safe_print("=" * 80)
    _safe_print(table)
    _safe_print("=" * 80)

    # Print top 10 hot leads with details
    hot = [l for l in leads if l.get("lead_tier") == "Hot"]
    if hot:
        _safe_print(f"\n[HOT] TOP HOT LEADS ({len(hot)}):")
        _safe_print("-" * 60)
        for i, lead in enumerate(hot[:10], 1):
            profile = lead.get("competitor_profile", {})
            tools = profile.get("tools_detected", [])
            _safe_print(f"\n  {i}. {lead['company_name']} (Score: {lead['lead_score']})")
            _safe_print(f"     Website:    {lead.get('website', 'N/A')}")
            _safe_print(f"     Tools:      {', '.join(tools) if tools else 'None detected'}")
            _safe_print(f"     K8s:        {'Yes' if profile.get('kubernetes') else 'No'}")
            _safe_print(f"     Renewal:    {lead.get('renewal_window', 'Unknown')}")
            _safe_print(f"     Angle:      {lead.get('outreach_angle', '')}")
            churn = lead.get("churn_signals", [])
            if churn:
                _safe_print(f"     [!] Churn:  {'; '.join(churn)}")


def _save_json(leads, filename=None):
    """Save leads to a local JSON file as backup."""
    logger = logging.getLogger("pipeline")
    filename = filename or f"leads_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

    # Prepare serializable data
    output = []
    for lead in leads:
        row = {
            "company_name":     lead.get("company_name", ""),
            "website":          lead.get("website", ""),
            "source":           lead.get("source", ""),
            "lead_score":       lead.get("lead_score", 0),
            "lead_tier":        lead.get("lead_tier", "Cold"),
            "outreach_angle":   lead.get("outreach_angle", ""),
            "renewal_window":   lead.get("renewal_window", "Unknown"),
            "competitor_tools": lead.get("competitor_profile", {}).get("tools_detected", []),
            "kubernetes":       lead.get("competitor_profile", {}).get("kubernetes", False),
            "cloud_provider":   lead.get("competitor_profile", {}).get("cloud_provider"),
            "industry":         lead.get("industry", ""),
            "region":           lead.get("region", ""),
        }
        output.append(row)

    with open(filename, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    logger.info("   → Saved %d leads to %s", len(output), filename)


# ─── Scheduler ───────────────────────────────────────────────────────────────

def run_scheduler():
    """Run the pipeline on a recurring schedule."""
    import schedule
    import time

    logger = logging.getLogger("scheduler")
    interval = config.SCHEDULE_INTERVAL_HOURS

    logger.info("Starting scheduler — pipeline will run every %d hours", interval)
    logger.info("Press Ctrl+C to stop\n")

    # Run immediately on start
    schedule.every(interval).hours.do(lambda: run_pipeline(dry_run=False))

    # First run
    run_pipeline(dry_run=False)

    while True:
        schedule.run_pending()
        time.sleep(60)


# ─── CLI ─────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GTM Engine — Observability Platform Go-To-Market Automation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --dry-run                  Discover, score, print to console
  python main.py --run                      Full pipeline with Google Sheets output
  python main.py --source yc github         Only discover from YC and GitHub
  python main.py --dry-run --source yc      Dry run with only YC source
  python main.py --schedule                 Run on recurring schedule
  python main.py -v --dry-run               Verbose/debug mode
        """,
    )
    parser.add_argument("--run", action="store_true",
                        help="Run the full pipeline and push to Google Sheets")
    parser.add_argument("--dry-run", action="store_true",
                        help="Run the pipeline but only print results (no Sheets push)")
    parser.add_argument("--source", nargs="+", choices=["yc", "github", "jobs", "g2"],
                        help="Limit discovery to specific sources")
    parser.add_argument("--schedule", action="store_true",
                        help="Run the pipeline on a recurring schedule")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable debug logging")

    args = parser.parse_args()
    setup_logging(verbose=args.verbose)

    if args.schedule:
        run_scheduler()
    elif args.run:
        run_pipeline(sources=args.source, dry_run=False)
    elif args.dry_run:
        run_pipeline(sources=args.source, dry_run=True)
    else:
        parser.print_help()
        print("\n💡 Quick start: python main.py --dry-run")
        sys.exit(0)


if __name__ == "__main__":
    main()
