"""Quick demo - discover 10 YC leads, enrich, score, and print."""
import logging
import config

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger("urllib3").setLevel(logging.WARNING)

# Skip BuiltWith for speed in demo
config.BUILTWITH_API_KEY = ""

import scraper
import competitor
import scoring
import renewal
import db

print("\n" + "=" * 70)
print("  GTM ENGINE - QUICK DEMO (10 leads)")
print("=" * 70)

# Step 1: Discover
print("\n>>> Step 1: Discovering leads from YC...")
leads = scraper.discover_yc_companies(max_results=10)
print(f"    Found {len(leads)} leads")

# Step 2: Enrich
print("\n>>> Step 2: Enriching with competitor detection...")
leads = competitor.enrich_all(leads)

# Step 3: Score
print("\n>>> Step 3: Scoring leads...")
leads = scoring.score_all(leads)

# Step 4: Renewal
print("\n>>> Step 4: Predicting renewals...")
leads = renewal.predict_all(leads)

# Step 5: Print
print("\n" + "=" * 70)
print("  RESULTS")
print("=" * 70)
print(db.format_leads_table(leads))

hot = sum(1 for l in leads if l.get("lead_tier") == "Hot")
warm = sum(1 for l in leads if l.get("lead_tier") == "Warm")
cold = sum(1 for l in leads if l.get("lead_tier") == "Cold")
print(f"\nHot: {hot}  Warm: {warm}  Cold: {cold}")

# Show details for scored leads
for lead in leads:
    score = lead.get("lead_score", 0)
    if score > 0:
        print(f"\n  {lead['company_name']} (Score: {score}, Tier: {lead['lead_tier']})")
        print(f"    Breakdown: {lead.get('score_breakdown', {})}")
        print(f"    Angle:     {lead.get('outreach_angle', '')}")
        print(f"    Renewal:   {lead.get('renewal_window', 'Unknown')}")
