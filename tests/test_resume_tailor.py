"""Tests for the Resume Tailoring Agent."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


MOCK_KEYWORDS_RESPONSE = '["Apache Spark", "PySpark", "Snowflake", "AWS EMR", "Python", "Kafka"]'

MOCK_TAILORED_TEXT = """Sneha Bankapalli
Senior Data Engineer | sneha@example.com

SUMMARY
  Results-driven Senior Data Engineer with 7+ years building production-grade
  pipelines using Apache Spark, PySpark, and Snowflake on AWS EMR.

EXPERIENCE
  Senior Data Engineer — SoFi (2021–Present)
  • Built real-time Kafka consumer pipelines processing 10M events/day.
  • Optimized PySpark jobs on AWS EMR, reducing runtime by 40%.

SKILLS
  Python, PySpark, Apache Spark, Snowflake, Kafka, AWS EMR, S3, Glue, SQL
"""


class TestExtractKeywords:
    @patch("job_hunter.agents.resume_tailor.call_claude", return_value=MOCK_KEYWORDS_RESPONSE)
    def test_returns_keyword_list(self, mock_claude):
        from job_hunter.agents.resume_tailor import extract_keywords
        result = extract_keywords("Looking for Apache Spark and Snowflake engineer")
        assert "Apache Spark" in result
        assert "Snowflake" in result
        assert len(result) <= 20

    @patch("job_hunter.agents.resume_tailor.call_claude", return_value="Spark\nPython\nKafka")
    def test_falls_back_on_invalid_json(self, mock_claude):
        from job_hunter.agents.resume_tailor import extract_keywords
        result = extract_keywords("Job description text")
        assert len(result) >= 1

    @patch("job_hunter.agents.resume_tailor.call_claude", return_value='```json\n["Spark", "Python"]\n```')
    def test_strips_markdown_fencing(self, mock_claude):
        from job_hunter.agents.resume_tailor import extract_keywords
        result = extract_keywords("Job description")
        assert "Spark" in result


class TestTailorResume:
    @patch("job_hunter.agents.resume_tailor.update_job")
    @patch("job_hunter.agents.resume_tailor._save_as_docx")
    @patch("job_hunter.agents.resume_tailor.call_claude")
    @patch("job_hunter.agents.resume_tailor.load_master_resume")
    def test_saves_docx_and_json(self, mock_load, mock_claude, mock_docx, mock_update, tmp_path):
        from job_hunter.agents.resume_tailor import tailor_resume
        import job_hunter.agents.resume_tailor as rt

        # Point output dir to tmp
        rt.RESUMES_DIR = tmp_path

        mock_load.return_value = {
            "candidate_name": "Sneha",
            "experience": ["Built Spark pipelines"],
            "skills": ["Python"],
        }
        mock_claude.side_effect = [MOCK_KEYWORDS_RESPONSE, MOCK_TAILORED_TEXT]

        path = tailor_resume("job001", "We need Spark and Python expert")

        assert path == tmp_path / "resume_job001.docx"
        mock_docx.assert_called_once()
        json_path = tmp_path / "resume_job001.json"
        assert json_path.exists()

    @patch("job_hunter.agents.resume_tailor.update_job")
    @patch("job_hunter.agents.resume_tailor._save_as_docx")
    @patch("job_hunter.agents.resume_tailor.call_claude")
    @patch("job_hunter.agents.resume_tailor.load_master_resume")
    def test_skips_when_already_tailored(self, mock_load, mock_claude, mock_docx, mock_update, tmp_path):
        from job_hunter.agents.resume_tailor import tailor_resume
        import job_hunter.agents.resume_tailor as rt

        rt.RESUMES_DIR = tmp_path

        # Pre-create the .docx
        existing = tmp_path / "resume_job_exists.docx"
        existing.write_text("exists")

        path = tailor_resume("job_exists", "JD text", force_refresh=False)

        assert path == existing
        mock_claude.assert_not_called()

    @patch("job_hunter.agents.resume_tailor.load_master_resume", side_effect=FileNotFoundError("no resume"))
    def test_returns_none_when_master_resume_missing(self, mock_load):
        from job_hunter.agents.resume_tailor import tailor_resume
        result = tailor_resume("job_fail", "JD text")
        assert result is None


class TestRunBatch:
    @patch("job_hunter.agents.resume_tailor.update_job")
    @patch("job_hunter.agents.resume_tailor._save_as_docx")
    @patch("job_hunter.agents.resume_tailor.call_claude")
    @patch("job_hunter.agents.resume_tailor.load_master_resume")
    def test_run_processes_all_jobs(self, mock_load, mock_claude, mock_docx, mock_update, tmp_path):
        from job_hunter.agents.resume_tailor import run
        import job_hunter.agents.resume_tailor as rt

        rt.RESUMES_DIR = tmp_path
        mock_load.return_value = {"candidate_name": "Sneha", "experience": ["Built things"], "skills": ["Python"]}
        mock_claude.return_value = MOCK_TAILORED_TEXT

        jobs = [
            {"job_id": "j1", "_jd_text": "Spark and Snowflake role"},
            {"job_id": "j2", "_jd_text": "Python and Kafka role"},
        ]

        with patch("job_hunter.agents.resume_tailor.extract_keywords", return_value=["Spark", "Python"]):
            result = run(jobs)

        assert len(result) == 2
        assert all("resume_path" in j for j in result)

    def test_run_handles_missing_jd_text(self):
        from job_hunter.agents.resume_tailor import run
        jobs = [{"job_id": "j_empty", "_jd_text": ""}]
        result = run(jobs)
        assert result[0]["resume_path"] is None
