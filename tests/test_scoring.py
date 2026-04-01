"""
Tests for the GTM Engine scoring module.
Run: python -m pytest tests/test_scoring.py -v
"""
import sys
import os

# Ensure project root is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import scoring
import config


def _make_lead(overrides=None):
    """Helper to build a test lead dict."""
    lead = {
        "company_name": "TestCo",
        "website": "https://testco.com",
        "source": "test",
        "region": "",
        "industry": "",
        "headcount_est": None,
        "raw_data": {},
        "competitor_profile": {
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
        },
        "website_data": {},
        "blog_data": {},
    }
    if overrides:
        for k, v in overrides.items():
            if isinstance(v, dict) and k in lead and isinstance(lead[k], dict):
                lead[k].update(v)
            else:
                lead[k] = v
    return lead


class TestScoreLead:
    """Tests for scoring.score_lead()"""

    def test_empty_lead_scores_zero(self):
        lead = _make_lead()
        score, breakdown = scoring.score_lead(lead)
        assert score == 0
        assert breakdown == {}

    def test_perfect_icp_scores_high(self):
        """A lead matching all criteria should score 90+."""
        lead = _make_lead({
            "region": "India",
            "industry": "SaaS",
            "headcount_est": 200,
            "raw_data": {
                "hiring_devops": True,
                "recent_funding": True,
                "description": "We are scaling our infrastructure rapidly",
            },
            "competitor_profile": {
                "tools_detected": ["Datadog", "Grafana"],
                "kubernetes": True,
                "cloud_provider": "AWS",
                "microservices_signals": True,
                "docker": True,
                "capabilities": {
                    "APM": True,
                    "RUM": True,
                    "Database Monitoring": False,
                    "Infra Monitoring": True,
                    "Log Monitoring": True,
                    "Kubernetes Monitoring": True,
                    "Synthetic Monitoring": False,
                },
            },
            "blog_data": {"has_observability_posts": True},
            "website_data": {"page_text": "scaling our monitoring"},
        })
        score, breakdown = scoring.score_lead(lead)
        assert score >= 90, f"Perfect ICP should score ≥90, got {score}. Breakdown: {breakdown}"

    def test_cold_lead_scores_low(self):
        """A completely unqualified lead should score <20."""
        lead = _make_lead({
            "region": "Brazil",
            "industry": "Agriculture",
            "headcount_est": 3,
        })
        score, _ = scoring.score_lead(lead)
        assert score < 20, f"Cold lead should score <20, got {score}"

    def test_region_match_india(self):
        lead = _make_lead({"region": "India"})
        score, breakdown = scoring.score_lead(lead)
        assert "region_match" in breakdown
        assert breakdown["region_match"] == config.SCORING_WEIGHTS["region_match"]

    def test_region_match_us(self):
        lead = _make_lead({"region": "US"})
        score, breakdown = scoring.score_lead(lead)
        assert "region_match" in breakdown

    def test_company_size_ideal(self):
        lead = _make_lead({"headcount_est": 200})
        score, breakdown = scoring.score_lead(lead)
        assert breakdown.get("company_size") == config.SCORING_WEIGHTS["company_size_ideal"]

    def test_company_size_large(self):
        lead = _make_lead({"headcount_est": 1000})
        score, breakdown = scoring.score_lead(lead)
        assert breakdown.get("company_size") == config.SCORING_WEIGHTS["company_size_large"]

    def test_competitor_tool_adds_points(self):
        lead = _make_lead({
            "competitor_profile": {
                "tools_detected": ["Datadog"],
                "kubernetes": False,
                "cloud_provider": None,
                "microservices_signals": False,
                "docker": False,
                "capabilities": {
                    "APM": False, "RUM": False, "Database Monitoring": False,
                    "Infra Monitoring": False, "Log Monitoring": False,
                    "Kubernetes Monitoring": False, "Synthetic Monitoring": False,
                },
            }
        })
        score, breakdown = scoring.score_lead(lead)
        assert "competitor_tool_detected" in breakdown
        assert breakdown["competitor_tool_detected"] == 15

    def test_kubernetes_adds_points(self):
        lead = _make_lead({
            "competitor_profile": {
                "tools_detected": [],
                "kubernetes": True,
                "cloud_provider": None,
                "microservices_signals": False,
                "docker": False,
                "capabilities": {
                    "APM": False, "RUM": False, "Database Monitoring": False,
                    "Infra Monitoring": False, "Log Monitoring": False,
                    "Kubernetes Monitoring": False, "Synthetic Monitoring": False,
                },
            }
        })
        score, breakdown = scoring.score_lead(lead)
        assert "kubernetes_usage" in breakdown

    def test_score_capped_at_100(self):
        """Even with all signals, score should not exceed 100."""
        lead = _make_lead({
            "region": "India",
            "industry": "SaaS",
            "headcount_est": 200,
            "raw_data": {
                "hiring_devops": True,
                "recent_funding": True,
                "description": "scaling infrastructure",
            },
            "competitor_profile": {
                "tools_detected": ["Datadog"],
                "kubernetes": True,
                "cloud_provider": "AWS",
                "microservices_signals": True,
                "docker": True,
                "capabilities": {
                    "APM": True, "RUM": True, "Database Monitoring": True,
                    "Infra Monitoring": True, "Log Monitoring": True,
                    "Kubernetes Monitoring": True, "Synthetic Monitoring": True,
                },
            },
            "blog_data": {"has_observability_posts": True},
            "website_data": {"page_text": "scaling our cloud"},
        })
        score, _ = scoring.score_lead(lead)
        assert score <= 100


class TestClassifyLead:
    def test_hot(self):
        assert scoring.classify_lead(85) == "Hot"

    def test_warm(self):
        assert scoring.classify_lead(60) == "Warm"

    def test_cold(self):
        assert scoring.classify_lead(30) == "Cold"

    def test_boundary_hot(self):
        assert scoring.classify_lead(75) == "Hot"

    def test_boundary_warm(self):
        assert scoring.classify_lead(50) == "Warm"


class TestRecommendOutreach:
    def test_competitor_angle(self):
        lead = _make_lead({
            "competitor_profile": {
                "tools_detected": ["Datadog"],
                "kubernetes": False, "cloud_provider": None,
                "microservices_signals": False, "docker": False,
                "capabilities": {
                    "APM": False, "RUM": False, "Database Monitoring": False,
                    "Infra Monitoring": False, "Log Monitoring": False,
                    "Kubernetes Monitoring": False, "Synthetic Monitoring": False,
                },
            }
        })
        angle = scoring.recommend_outreach_angle(lead, {"competitor_tool_detected": 15})
        assert "Datadog" in angle
        assert "cost" in angle.lower()

    def test_k8s_angle(self):
        lead = _make_lead({
            "competitor_profile": {
                "tools_detected": [],
                "kubernetes": True, "cloud_provider": None,
                "microservices_signals": False, "docker": False,
                "capabilities": {
                    "APM": False, "RUM": False, "Database Monitoring": False,
                    "Infra Monitoring": False, "Log Monitoring": False,
                    "Kubernetes Monitoring": False, "Synthetic Monitoring": False,
                },
            }
        })
        angle = scoring.recommend_outreach_angle(lead, {})
        assert "k8s" in angle.lower() or "K8s" in angle

    def test_fallback_angle(self):
        lead = _make_lead()
        angle = scoring.recommend_outreach_angle(lead, {})
        assert len(angle) > 0  # Should always produce something
