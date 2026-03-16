"""Extended tests for sheets_client — covers gspread-dependent functions via mocking."""

from datetime import date, timedelta
from unittest.mock import MagicMock, call, patch

import pytest

from job_hunter.utils.sheets_client import (
    COLUMNS,
    JobStatus,
    append_job,
    find_job_by_id,
    get_all_jobs,
    get_jobs_by_status,
    update_job,
)


def _make_mock_sheet(rows=None):
    """Return a mock gspread worksheet with controllable row data."""
    sheet = MagicMock()
    all_rows = [COLUMNS] + (rows or [])
    sheet.get_all_values.return_value = all_rows
    sheet.row_values.return_value = COLUMNS
    return sheet


def _make_job_row(job_id="j1", company="Stripe", title="SDE", status=JobStatus.NEW, applied_date=""):
    row = [""] * len(COLUMNS)
    row[COLUMNS.index("job_id")] = job_id
    row[COLUMNS.index("company")] = company
    row[COLUMNS.index("title")] = title
    row[COLUMNS.index("status")] = status
    row[COLUMNS.index("applied_date")] = applied_date
    return row


@patch("job_hunter.utils.sheets_client._get_sheet")
class TestAppendJob:
    def test_appends_row_to_sheet(self, mock_get_sheet):
        sheet = _make_mock_sheet()
        mock_get_sheet.return_value = sheet

        job_id = append_job({"company": "Stripe", "title": "SDE", "location": "Seattle"})

        assert sheet.append_row.called
        assert isinstance(job_id, str)
        assert len(job_id) == 8

    def test_uses_provided_job_id(self, mock_get_sheet):
        sheet = _make_mock_sheet()
        mock_get_sheet.return_value = sheet

        returned_id = append_job({"job_id": "abc12345", "company": "Co"})
        assert returned_id == "abc12345"

    def test_sets_default_status_new(self, mock_get_sheet):
        sheet = _make_mock_sheet()
        mock_get_sheet.return_value = sheet

        append_job({"company": "Co", "title": "Role"})
        appended_row = sheet.append_row.call_args[0][0]
        status_idx = COLUMNS.index("status")
        assert appended_row[status_idx] == JobStatus.NEW


@patch("job_hunter.utils.sheets_client._get_sheet")
class TestGetAllJobs:
    def test_returns_empty_when_only_header(self, mock_get_sheet):
        sheet = MagicMock()
        sheet.get_all_values.return_value = [COLUMNS]
        mock_get_sheet.return_value = sheet

        result = get_all_jobs()
        assert result == []

    def test_returns_all_data_rows(self, mock_get_sheet):
        rows = [_make_job_row("j1"), _make_job_row("j2", company="Databricks")]
        sheet = _make_mock_sheet(rows)
        mock_get_sheet.return_value = sheet

        result = get_all_jobs()
        assert len(result) == 2
        assert result[0]["job_id"] == "j1"
        assert result[1]["company"] == "Databricks"

    def test_skips_empty_rows(self, mock_get_sheet):
        sheet = MagicMock()
        sheet.get_all_values.return_value = [COLUMNS, _make_job_row("j1"), []]
        mock_get_sheet.return_value = sheet

        result = get_all_jobs()
        assert len(result) == 1


@patch("job_hunter.utils.sheets_client._get_sheet")
class TestUpdateJob:
    def test_updates_matching_row(self, mock_get_sheet):
        rows = [_make_job_row("j1", status=JobStatus.NEW)]
        sheet = _make_mock_sheet(rows)
        mock_get_sheet.return_value = sheet

        result = update_job("j1", {"status": JobStatus.APPLIED, "ats_score": "85"})

        assert result is True
        sheet.update.assert_called_once()

    def test_returns_false_when_not_found(self, mock_get_sheet):
        sheet = _make_mock_sheet([])
        mock_get_sheet.return_value = sheet

        result = update_job("nonexistent", {"status": JobStatus.APPLIED})
        assert result is False


@patch("job_hunter.utils.sheets_client._get_sheet")
class TestFindJobById:
    def test_finds_existing_job(self, mock_get_sheet):
        rows = [_make_job_row("j_target", company="Snowflake", title="DE")]
        sheet = _make_mock_sheet(rows)
        mock_get_sheet.return_value = sheet

        result = find_job_by_id("j_target")
        assert result is not None
        assert result["company"] == "Snowflake"

    def test_returns_none_when_not_found(self, mock_get_sheet):
        sheet = _make_mock_sheet([])
        mock_get_sheet.return_value = sheet

        result = find_job_by_id("missing")
        assert result is None


@patch("job_hunter.utils.sheets_client._get_sheet")
class TestGetJobsByStatus:
    def test_filters_by_status(self, mock_get_sheet):
        rows = [
            _make_job_row("j1", status=JobStatus.NEW),
            _make_job_row("j2", status=JobStatus.APPLIED),
            _make_job_row("j3", status=JobStatus.NEW),
        ]
        sheet = _make_mock_sheet(rows)
        mock_get_sheet.return_value = sheet

        result = get_jobs_by_status(JobStatus.NEW)
        assert len(result) == 2
        assert all(j["status"] == JobStatus.NEW for j in result)
