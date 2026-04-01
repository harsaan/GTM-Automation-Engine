"""
Tests for the GTM Engine competitor detection module.
Run: python -m pytest tests/test_competitor.py -v
"""
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import competitor


class TestDetectFromText:
    """Test text-based competitor and tech detection."""

    def test_detect_datadog_in_text(self):
        text = "We use Datadog for monitoring our production systems."
        signals = competitor.detect_from_text(text)
        assert "Datadog" in signals["tools_detected"]

    def test_detect_new_relic_in_text(self):
        text = "Our APM is powered by New Relic and we love the dashboard."
        signals = competitor.detect_from_text(text)
        assert "New Relic" in signals["tools_detected"]

    def test_detect_multiple_tools(self):
        text = "We migrated from Splunk to Grafana and Prometheus for our k8s cluster."
        signals = competitor.detect_from_text(text)
        assert "Splunk" in signals["tools_detected"]
        assert "Grafana" in signals["tools_detected"]
        assert "Prometheus" in signals["tools_detected"]
        assert signals["kubernetes"] is True

    def test_detect_kubernetes(self):
        text = "Our infrastructure runs on Kubernetes with Helm charts."
        signals = competitor.detect_from_text(text)
        assert signals["kubernetes"] is True

    def test_detect_aws(self):
        text = "All of our services are deployed on AWS using ECS."
        signals = competitor.detect_from_text(text)
        assert signals["cloud_provider"] == "AWS"

    def test_detect_microservices(self):
        text = "We operate a microservices architecture with gRPC."
        signals = competitor.detect_from_text(text)
        assert signals["microservices_signals"] is True

    def test_detect_capabilities(self):
        text = "We need APM, log monitoring, and infrastructure monitoring."
        signals = competitor.detect_from_text(text)
        assert signals["capabilities"]["APM"] is True
        assert signals["capabilities"]["Log Monitoring"] is True
        assert signals["capabilities"]["Infra Monitoring"] is True

    def test_no_false_positives_on_empty_text(self):
        signals = competitor.detect_from_text("")
        assert signals["tools_detected"] == []
        assert signals["kubernetes"] is False
        assert signals["cloud_provider"] is None

    def test_detect_elk_stack(self):
        text = "We use Elasticsearch, Logstash, and Kibana for log management."
        signals = competitor.detect_from_text(text)
        assert "ELK" in signals["tools_detected"] or "Elastic" in signals["tools_detected"]

    def test_detect_cloudwatch(self):
        text = "Our monitoring is handled by AWS CloudWatch and X-Ray tracing."
        signals = competitor.detect_from_text(text)
        assert "AWS CloudWatch" in signals["tools_detected"]

    def test_detect_appdynamics(self):
        text = "AppDynamics gives us full visibility into our Java applications."
        signals = competitor.detect_from_text(text)
        assert "AppDynamics" in signals["tools_detected"]


class TestMergeProfile:
    def test_merge_tools(self):
        base = competitor._empty_signals()
        base["tools_detected"] = ["Datadog"]
        new = competitor._empty_signals()
        new["tools_detected"] = ["Grafana"]
        competitor._merge_profile(base, new)
        assert "Datadog" in base["tools_detected"]
        assert "Grafana" in base["tools_detected"]

    def test_merge_no_duplicates(self):
        base = competitor._empty_signals()
        base["tools_detected"] = ["Datadog"]
        new = competitor._empty_signals()
        new["tools_detected"] = ["Datadog"]
        competitor._merge_profile(base, new)
        assert base["tools_detected"].count("Datadog") == 1

    def test_merge_booleans(self):
        base = competitor._empty_signals()
        new = competitor._empty_signals()
        new["kubernetes"] = True
        new["capabilities"]["APM"] = True
        competitor._merge_profile(base, new)
        assert base["kubernetes"] is True
        assert base["capabilities"]["APM"] is True


class TestBuildCompetitorProfile:
    def test_builds_from_raw_data(self):
        lead = {
            "website": "",
            "raw_data": {
                "competitor_reviewed": "Datadog",
            },
        }
        profile = competitor.build_competitor_profile(lead)
        assert "Datadog" in profile["tools_detected"]
