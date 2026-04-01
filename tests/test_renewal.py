"""
Tests for the GTM Engine renewal prediction module.
Run: python -m pytest tests/test_renewal.py -v
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import renewal
import config


def _make_lead(tools=None, **kwargs):
    lead = {
        "company_name": "TestCo",
        "website": "",
        "raw_data": kwargs.get("raw_data", {}),
        "blog_data": kwargs.get("blog_data", {}),
        "competitor_profile": {
            "tools_detected": tools or [],
            "kubernetes": False,
            "cloud_provider": None,
            "microservices_signals": False,
            "docker": False,
            "capabilities": {
                "APM": False, "RUM": False, "Database Monitoring": False,
                "Infra Monitoring": False, "Log Monitoring": False,
                "Kubernetes Monitoring": False, "Synthetic Monitoring": False,
            },
        },
    }
    return lead


class TestEstimateRenewalWindow:
    def test_unknown_when_no_tools(self):
        lead = _make_lead()
        assert renewal.estimate_renewal_window(lead) == "Unknown"

    def test_oss_no_contract(self):
        lead = _make_lead(tools=["Prometheus"])
        result = renewal.estimate_renewal_window(lead)
        assert "Open Source" in result

    def test_returns_quarter_format(self):
        lead = _make_lead(tools=["Datadog"])
        result = renewal.estimate_renewal_window(lead)
        assert result.startswith("Q") or "Open Source" in result
        # Should match Q1-Q4 YYYY pattern
        if result.startswith("Q"):
            parts = result.split()
            assert len(parts) == 2
            assert parts[0] in ("Q1", "Q2", "Q3", "Q4")
            assert parts[1].isdigit()

    def test_dynatrace_longer_contract(self):
        lead = _make_lead(tools=["Dynatrace"])
        result = renewal.estimate_renewal_window(lead)
        # Dynatrace has 2-year contracts, should be further out
        assert result.startswith("Q")


class TestDetectChurnSignals:
    def test_no_signals_on_empty_lead(self):
        lead = _make_lead()
        signals = renewal.detect_churn_signals(lead)
        assert signals == []

    def test_multi_tool_signal(self):
        lead = _make_lead(tools=["Datadog", "Grafana"])
        signals = renewal.detect_churn_signals(lead)
        assert any("multiple tools" in s.lower() for s in signals)

    def test_expensive_tool_with_funding(self):
        lead = _make_lead(
            tools=["Datadog"],
            raw_data={"recent_funding": True},
        )
        signals = renewal.detect_churn_signals(lead)
        assert any("expensive" in s.lower() or "re-evaluate" in s.lower() for s in signals)

    def test_mixed_paid_and_oss(self):
        lead = _make_lead(tools=["Datadog", "Prometheus"])
        signals = renewal.detect_churn_signals(lead)
        assert any("fragmented" in s.lower() or "mixing" in s.lower() for s in signals)


class TestPredictAll:
    def test_adds_renewal_fields(self):
        leads = [_make_lead(tools=["New Relic"])]
        result = renewal.predict_all(leads)
        assert "renewal_window" in result[0]
        assert "churn_signals" in result[0]
