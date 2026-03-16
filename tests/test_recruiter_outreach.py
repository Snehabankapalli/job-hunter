"""Tests for the Recruiter Outreach Agent."""

from unittest.mock import patch

import pytest


MOCK_LINKEDIN_MSG = "Hi! I'm a Senior Data Engineer with 7 years in Spark/Snowflake. Interested in the Data Engineer role at Stripe. Open to discussing H1B sponsorship. Would love to connect!"
MOCK_COVER_LETTER = "Dear Hiring Team,\n\nI am excited to apply for the Senior Data Engineer role at Stripe..."


class TestGenerateLinkedinMessage:
    @patch("job_hunter.agents.recruiter_outreach.update_job")
    @patch("job_hunter.agents.recruiter_outreach.call_claude", return_value=MOCK_LINKEDIN_MSG)
    def test_creates_output_file(self, mock_claude, mock_update, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        msg = ro.generate_linkedin_message("job001", "Stripe", "Senior Data Engineer", "Seattle, WA")

        assert msg == MOCK_LINKEDIN_MSG
        output_file = tmp_path / "job001_linkedin_msg.txt"
        assert output_file.exists()
        assert "Stripe" in output_file.read_text(encoding="utf-8")

    @patch("job_hunter.agents.recruiter_outreach.call_claude", side_effect=RuntimeError("API error"))
    def test_returns_none_on_claude_failure(self, mock_claude, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        result = ro.generate_linkedin_message("job_fail", "Company", "Role", "Remote")
        assert result is None


class TestGenerateCoverLetter:
    @patch("job_hunter.agents.recruiter_outreach.update_job")
    @patch("job_hunter.agents.recruiter_outreach.call_claude", return_value=MOCK_COVER_LETTER)
    def test_creates_cover_letter_file(self, mock_claude, mock_update, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        letter = ro.generate_cover_letter("job001", "Stripe", "Senior Data Engineer", "Build Spark pipelines at scale.")

        assert letter is not None
        assert "Dear Hiring Team" in letter
        output_file = tmp_path / "job001_cover_letter.txt"
        assert output_file.exists()

    @patch("job_hunter.agents.recruiter_outreach.call_claude", side_effect=RuntimeError("API error"))
    def test_returns_none_on_failure(self, mock_claude, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        result = ro.generate_cover_letter("j_fail", "Co", "Role", "JD text")
        assert result is None


class TestRunBatch:
    @patch("job_hunter.agents.recruiter_outreach.update_job")
    @patch("job_hunter.agents.recruiter_outreach.call_claude")
    def test_run_generates_for_all_jobs(self, mock_claude, mock_update, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        mock_claude.side_effect = [MOCK_LINKEDIN_MSG, MOCK_COVER_LETTER, MOCK_LINKEDIN_MSG, MOCK_COVER_LETTER]

        jobs = [
            {"job_id": "j1", "company": "Stripe", "title": "SDE", "location": "Seattle", "_jd_text": "JD text 1"},
            {"job_id": "j2", "company": "Databricks", "title": "Staff SDE", "location": "Remote", "_jd_text": "JD text 2"},
        ]

        result = ro.run(jobs)

        assert len(result) == 2
        assert all("linkedin_msg_path" in j for j in result)
        assert all("cover_letter_path" in j for j in result)
        assert mock_update.call_count == 2

    @patch("job_hunter.agents.recruiter_outreach.update_job")
    @patch("job_hunter.agents.recruiter_outreach.call_claude", return_value=MOCK_LINKEDIN_MSG)
    def test_run_skips_cover_letter_when_no_jd(self, mock_claude, mock_update, tmp_path):
        import job_hunter.agents.recruiter_outreach as ro
        ro.OUTREACH_DIR = tmp_path

        jobs = [{"job_id": "j_nodesc", "company": "Co", "title": "Role", "location": "Remote", "_jd_text": ""}]
        result = ro.run(jobs)

        assert result[0]["cover_letter_path"] is None
