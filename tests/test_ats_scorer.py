"""Tests for the ATS Scoring Agent."""

import json
from pathlib import Path
from unittest.mock import MagicMock, mock_open, patch

import pytest

from job_hunter.agents.ats_scorer import score_resume


MOCK_SCORE_RESPONSE = json.dumps({
    "score": 85,
    "matched_keywords": ["Apache Spark", "PySpark", "Snowflake", "AWS", "Python"],
    "missing_keywords": ["Scala", "Kafka", "dbt"],
    "suggestions": ["Add Kafka experience", "Mention dbt usage"],
    "revised_summary": "",
})

MOCK_LOW_SCORE_RESPONSE = json.dumps({
    "score": 55,
    "matched_keywords": ["Python", "SQL"],
    "missing_keywords": ["Spark", "Kafka", "Snowflake", "AWS", "PySpark"],
    "suggestions": ["Add Spark projects", "Mention AWS certifications"],
    "revised_summary": "Experienced data engineer with Python and SQL skills.",
})


class TestScoreResume:
    @patch("job_hunter.agents.ats_scorer._load_resume_text", return_value="Sample tailored resume text")
    @patch("job_hunter.agents.ats_scorer.call_claude", return_value=MOCK_SCORE_RESPONSE)
    @patch("job_hunter.agents.ats_scorer.update_job")
    def test_returns_score_and_details(self, mock_update, mock_claude, mock_load):
        score, details = score_resume("job123", "Job description text", "/fake/path/resume.docx")

        assert score == 85
        assert "matched_keywords" in details
        assert "missing_keywords" in details
        assert len(details["matched_keywords"]) == 5

    @patch("job_hunter.agents.ats_scorer._load_resume_text", return_value="Sample resume")
    @patch("job_hunter.agents.ats_scorer.call_claude", return_value=MOCK_LOW_SCORE_RESPONSE)
    @patch("job_hunter.agents.ats_scorer.update_job")
    def test_low_score_includes_suggestions(self, mock_update, mock_claude, mock_load):
        score, details = score_resume("job456", "Job description", "/fake/resume.docx")

        assert score == 55
        assert len(details["suggestions"]) > 0
        assert details["revised_summary"] != ""

    @patch("job_hunter.agents.ats_scorer._load_resume_text", return_value=None)
    def test_missing_resume_returns_zero(self, mock_load):
        score, details = score_resume("job789", "JD text", "/nonexistent.docx")

        assert score == 0
        assert "error" in details

    @patch("job_hunter.agents.ats_scorer._load_resume_text", return_value="Resume text")
    @patch("job_hunter.agents.ats_scorer.call_claude", return_value='{"score": 72, "matched_keywords": [], "missing_keywords": ["Spark"], "suggestions": [], "revised_summary": ""}')
    @patch("job_hunter.agents.ats_scorer.update_job")
    def test_update_job_called_with_score(self, mock_update, mock_claude, mock_load):
        """update_job is called by run(), not score_resume() directly."""
        from job_hunter.agents.ats_scorer import run
        jobs = [{"job_id": "job321", "_jd_text": "JD", "resume_path": "/resume.docx"}]
        result = run(jobs, retry_tailor_on_fail=False)
        mock_update.assert_called_once()
        call_args = mock_update.call_args[0]
        assert call_args[0] == "job321"
        assert "ats_score" in call_args[1]
        assert call_args[1]["ats_score"] == "72"


class TestRunWithRetry:
    @patch("job_hunter.agents.ats_scorer.update_job")
    @patch("job_hunter.agents.ats_scorer.score_resume", return_value=(90, {"matched_keywords": [], "missing_keywords": []}))
    def test_no_retry_when_score_passes(self, mock_score, mock_update):
        from job_hunter.agents.ats_scorer import run

        jobs = [{"job_id": "j1", "_jd_text": "jd", "resume_path": "/r.docx"}]
        result = run(jobs, retry_tailor_on_fail=True)

        assert mock_score.call_count == 1
        assert result[0]["ats_score"] == 90

    @patch("job_hunter.agents.resume_tailor.tailor_resume", return_value=Path("/new_resume.docx"))
    @patch("job_hunter.agents.ats_scorer.update_job")
    @patch("job_hunter.agents.ats_scorer.score_resume")
    def test_retry_triggered_when_score_below_threshold(self, mock_score, mock_update, mock_tailor):
        from job_hunter.agents.ats_scorer import run

        # First call: fail; second call (after retry tailor): pass
        mock_score.side_effect = [
            (60, {"matched_keywords": [], "missing_keywords": ["Spark", "Kafka"], "suggestions": ["Add Spark"]}),
            (82, {"matched_keywords": ["Spark"], "missing_keywords": []}),
        ]

        jobs = [{"job_id": "j1", "_jd_text": "jd", "resume_path": "/r.docx"}]
        result = run(jobs, retry_tailor_on_fail=True)

        assert mock_score.call_count == 2
        assert mock_tailor.call_count == 1
