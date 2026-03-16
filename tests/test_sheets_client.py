"""Tests for Google Sheets client utilities."""

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from job_hunter.utils.sheets_client import (
    COLUMNS,
    JobStatus,
    _dict_to_row,
    _row_to_dict,
    get_stale_applications,
)


class TestRowSerialization:
    def test_dict_to_row_fills_all_columns(self):
        record = {"job_id": "abc", "company": "Stripe", "title": "SDE"}
        row = _dict_to_row(record)
        assert len(row) == len(COLUMNS)
        assert row[0] == "abc"
        assert row[1] == "Stripe"

    def test_dict_to_row_empty_record(self):
        row = _dict_to_row({})
        assert all(v == "" for v in row)

    def test_row_to_dict_pads_short_rows(self):
        short_row = ["id1", "Company"]
        result = _row_to_dict(short_row)
        assert result["job_id"] == "id1"
        assert result["company"] == "Company"
        assert result["title"] == ""

    def test_round_trip(self):
        original = {col: f"val_{col}" for col in COLUMNS}
        row = _dict_to_row(original)
        recovered = _row_to_dict(row)
        assert recovered == original


class TestGetStaleApplications:
    def _make_applied_job(self, days_ago: int, status: str = JobStatus.APPLIED) -> dict:
        applied_date = (date.today() - timedelta(days=days_ago)).isoformat()
        return {
            "job_id": f"job_{days_ago}",
            "company": "Test Co",
            "title": "Engineer",
            "status": status,
            "applied_date": applied_date,
            "follow_up_date": "",
        }

    @patch("job_hunter.utils.sheets_client.get_all_jobs")
    def test_returns_old_applications(self, mock_get):
        mock_get.return_value = [self._make_applied_job(10)]
        result = get_stale_applications(after_days=7)
        assert len(result) == 1

    @patch("job_hunter.utils.sheets_client.get_all_jobs")
    def test_excludes_recent_applications(self, mock_get):
        mock_get.return_value = [self._make_applied_job(3)]
        result = get_stale_applications(after_days=7)
        assert len(result) == 0

    @patch("job_hunter.utils.sheets_client.get_all_jobs")
    def test_excludes_non_applied_status(self, mock_get):
        mock_get.return_value = [self._make_applied_job(10, status=JobStatus.READY_TO_APPLY)]
        result = get_stale_applications(after_days=7)
        assert len(result) == 0

    @patch("job_hunter.utils.sheets_client.get_all_jobs")
    def test_ignores_jobs_without_applied_date(self, mock_get):
        job = self._make_applied_job(10)
        job["applied_date"] = ""
        mock_get.return_value = [job]
        result = get_stale_applications(after_days=7)
        assert len(result) == 0


class TestJobStatus:
    def test_status_constants_are_strings(self):
        assert isinstance(JobStatus.NEW, str)
        assert isinstance(JobStatus.APPLIED, str)
        assert isinstance(JobStatus.READY_TO_APPLY, str)
