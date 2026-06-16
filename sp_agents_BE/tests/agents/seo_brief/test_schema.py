import pytest
from pydantic import ValidationError

from agents.seo_brief.schema import SEOBrief, SEOBriefRequest


class TestSEOBriefRequest:
    def test_defaults(self):
        req = SEOBriefRequest(keyword_cluster=["kw"], competitors=["example.com"])
        assert req.geo == "us"
        assert req.client_id == "default"

    def test_custom_values(self):
        req = SEOBriefRequest(
            keyword_cluster=["injury lawyer"],
            geo="uk",
            competitors=["rival.com"],
            client_id="client_1",
        )
        assert req.geo == "uk"
        assert req.client_id == "client_1"


class TestSEOBrief:
    def _valid_data(self):
        return {
            "title": "Best Injury Lawyer",
            "meta_description": "Find the best injury lawyer near you.",
            "target_keyword": "injury lawyer",
            "cluster_keywords": ["accident lawyer"],
            "h1": "Top Injury Lawyers",
            "h2_headings": ["How to Choose"],
            "internal_link_suggestions": ["/contact"],
            "word_count_target": 1500,
            "brief_outline": "This covers injury law. It explains how to choose. It covers costs.",
            "confidence_score": 0.9,
            "asana_task_id": "12345",
        }

    def test_valid(self):
        brief = SEOBrief(**self._valid_data())
        assert brief.title == "Best Injury Lawyer"

    def test_meta_description_over_160_chars_raises(self):
        data = self._valid_data()
        data["meta_description"] = "x" * 161
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_confidence_score_above_1_raises(self):
        data = self._valid_data()
        data["confidence_score"] = 1.1
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_confidence_score_below_0_raises(self):
        data = self._valid_data()
        data["confidence_score"] = -0.1
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_confidence_score_at_boundaries_valid(self):
        data = self._valid_data()
        data["confidence_score"] = 0.0
        brief = SEOBrief(**data)
        assert brief.confidence_score == 0.0
        data["confidence_score"] = 1.0
        brief = SEOBrief(**data)
        assert brief.confidence_score == 1.0

    def test_word_count_target_zero_raises(self):
        data = self._valid_data()
        data["word_count_target"] = 0
        with pytest.raises(ValidationError):
            SEOBrief(**data)

    def test_empty_keyword_cluster_raises(self):
        with pytest.raises(ValidationError):
            SEOBriefRequest(keyword_cluster=[], competitors=["example.com"])

    def test_empty_competitors_raises(self):
        with pytest.raises(ValidationError):
            SEOBriefRequest(keyword_cluster=["kw"], competitors=[])
