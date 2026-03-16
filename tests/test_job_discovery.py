"""Tests for the Job Discovery Agent."""

import json
from unittest.mock import MagicMock, patch

import pytest

from job_hunter.agents.job_discovery import (
    MOCK_JOBS,
    _deduplicate,
    _score_h1b,
)


class TestH1bScorer:
    def test_confirmed_when_positive_keyword_present(self):
        assert _score_h1b("We sponsor H1B visas for all qualified candidates.") == "Confirmed"

    def test_unlikely_when_negative_keyword_present(self):
        assert _score_h1b("No sponsorship available. Must be authorized to work in the US.") == "Unlikely"

    def test_not_mentioned_when_no_keywords(self):
        assert _score_h1b("Join our team and build great software.") == "Not mentioned"

    def test_negative_takes_precedence(self):
        # If both signals present, negative wins
        assert _score_h1b("No sponsorship. H1B not available.") == "Unlikely"

    def test_case_insensitive(self):
        assert _score_h1b("VISA SPONSORSHIP IS AVAILABLE.") == "Confirmed"


class TestDeduplicate:
    def test_removes_existing_jobs(self):
        existing = [{"company": "Stripe", "title": "Senior Data Engineer"}]
        new_jobs = [
            {"company": "Stripe", "title": "Senior Data Engineer"},
            {"company": "Databricks", "title": "Staff Data Engineer"},
        ]
        with patch("job_hunter.agents.job_discovery.get_all_jobs", return_value=existing):
            result = _deduplicate(new_jobs)
        assert len(result) == 1
        assert result[0]["company"] == "Databricks"

    def test_case_insensitive_dedup(self):
        existing = [{"company": "stripe", "title": "senior data engineer"}]
        new_jobs = [{"company": "Stripe", "title": "Senior Data Engineer"}]
        with patch("job_hunter.agents.job_discovery.get_all_jobs", return_value=existing):
            result = _deduplicate(new_jobs)
        assert len(result) == 0

    def test_empty_tracker_returns_all(self):
        with patch("job_hunter.agents.job_discovery.get_all_jobs", return_value=[]):
            result = _deduplicate(MOCK_JOBS)
        assert len(result) == len(MOCK_JOBS)


class TestRunMockMode:
    @patch("job_hunter.agents.job_discovery.append_job", return_value="abc123")
    @patch("job_hunter.agents.job_discovery.get_all_jobs", return_value=[])
    @patch("job_hunter.agents.job_discovery._enrich_with_claude")
    def test_run_mock_adds_jobs_to_sheet(self, mock_enrich, mock_get, mock_append):
        from job_hunter.agents import job_discovery

        # Enrichment just passes through
        mock_enrich.side_effect = lambda jobs: jobs

        result = job_discovery.run(use_mock=True, enrich=True)

        assert len(result) > 0
        assert mock_append.called

    @patch("job_hunter.agents.job_discovery.append_job")
    @patch("job_hunter.agents.job_discovery.get_all_jobs", return_value=[])
    @patch("job_hunter.agents.job_discovery._enrich_with_claude")
    def test_run_filters_unlikely_h1b(self, mock_enrich, mock_get, mock_append):
        from job_hunter.agents import job_discovery

        mock_enrich.side_effect = lambda jobs: jobs

        result = job_discovery.run(use_mock=True, enrich=False)

        # Airbnb mock job has "Not mentioned" status, not "Unlikely" — it should pass through
        # Verify no "Unlikely" jobs are included
        assert all(j.get("h1b_status") != "Unlikely" for j in result)
