"""Tests for the Follow-up Tracker Agent."""

from datetime import date, timedelta
from unittest.mock import patch

import pytest


def _stale_job(days_ago: int = 10) -> dict:
    applied = (date.today() - timedelta(days=days_ago)).isoformat()
    return {
        "job_id": "j_stale",
        "company": "Stripe",
        "title": "Senior Data Engineer",
        "applied_date": applied,
        "status": "APPLIED",
        "follow_up_date": "",
    }


MOCK_EMAIL = "Subject: Following up on Senior Data Engineer role\n\nHi, I wanted to follow up on my application..."
MOCK_LINKEDIN = "Hi! Just checking in on the Senior Data Engineer role I applied for. Any updates?"


class TestDaysSince:
    def test_calculates_correct_days(self):
        from job_hunter.agents.followup_tracker import _days_since
        past = (date.today() - timedelta(days=5)).isoformat()
        assert _days_since(past) == 5

    def test_returns_none_on_invalid_format(self):
        from job_hunter.agents.followup_tracker import _days_since
        assert _days_since("not-a-date") is None
        assert _days_since("") is None

    def test_returns_zero_for_today(self):
        from job_hunter.agents.followup_tracker import _days_since
        assert _days_since(date.today().isoformat()) == 0


class TestGenerateFollowup:
    @patch("job_hunter.agents.followup_tracker.call_claude")
    def test_creates_followup_file(self, mock_claude, tmp_path):
        import job_hunter.agents.followup_tracker as ft
        ft.FOLLOWUPS_DIR = tmp_path

        mock_claude.side_effect = [MOCK_EMAIL, MOCK_LINKEDIN]

        result = ft.generate_followup(_stale_job(10))

        assert result is not None
        assert "email" in result
        assert "linkedin" in result
        output_file = tmp_path / "j_stale_followup.txt"
        assert output_file.exists()
        content = output_file.read_text(encoding="utf-8")
        assert "Stripe" in content
        assert "EMAIL" in content
        assert "LINKEDIN" in content

    @patch("job_hunter.agents.followup_tracker.call_claude", side_effect=RuntimeError("API error"))
    def test_returns_none_on_failure(self, mock_claude, tmp_path):
        import job_hunter.agents.followup_tracker as ft
        ft.FOLLOWUPS_DIR = tmp_path

        result = ft.generate_followup(_stale_job(10))
        assert result is None


class TestRunDaily:
    @patch("job_hunter.agents.followup_tracker.call_claude")
    @patch("job_hunter.agents.followup_tracker.update_job")
    @patch("job_hunter.agents.followup_tracker.get_all_jobs", return_value=[])
    @patch("job_hunter.agents.followup_tracker.get_stale_applications")
    def test_run_generates_followups_for_stale(self, mock_stale, mock_all, mock_update, mock_claude, tmp_path):
        import job_hunter.agents.followup_tracker as ft
        ft.FOLLOWUPS_DIR = tmp_path

        mock_stale.return_value = [_stale_job(10)]
        mock_claude.side_effect = [MOCK_EMAIL, MOCK_LINKEDIN]

        result = ft.run()

        assert result["followups_generated"] == 1
        mock_update.assert_called_once()

    @patch("job_hunter.agents.followup_tracker.get_stale_applications", return_value=[])
    @patch("job_hunter.agents.followup_tracker.get_all_jobs", return_value=[])
    def test_run_returns_zero_when_no_stale(self, mock_all, mock_stale):
        from job_hunter.agents.followup_tracker import run
        result = run()
        assert result["followups_generated"] == 0

    @patch("job_hunter.agents.followup_tracker.call_claude")
    @patch("job_hunter.agents.followup_tracker.update_job")
    @patch("job_hunter.agents.followup_tracker.get_all_jobs", return_value=[])
    @patch("job_hunter.agents.followup_tracker.get_stale_applications")
    def test_no_duplicate_followup_same_day(self, mock_stale, mock_all, mock_update, mock_claude, tmp_path):
        import job_hunter.agents.followup_tracker as ft
        ft.FOLLOWUPS_DIR = tmp_path

        # Job already followed up today
        job = _stale_job(10)
        job["follow_up_date"] = date.today().isoformat()
        mock_stale.return_value = [job]

        result = ft.run()

        assert result["followups_generated"] == 0
        mock_claude.assert_not_called()
