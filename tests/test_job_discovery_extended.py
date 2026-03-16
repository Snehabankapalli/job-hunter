"""Extended tests for job_discovery — covers Claude enrichment and Adzuna paths."""

from unittest.mock import MagicMock, patch

import pytest


MOCK_CLAUDE_ENRICHMENT = """SUMMARY: Senior Data Engineer role at Stripe building real-time pipelines.
H1B_STATUS: Confirmed
KEY_SKILLS: Apache Spark, PySpark, Snowflake, Kafka, Python, AWS EMR, SQL, Scala
SALARY: $160k–$200k"""


class TestEnrichWithClaude:
    @patch("job_hunter.agents.job_discovery.call_claude", return_value=MOCK_CLAUDE_ENRICHMENT)
    def test_adds_jd_summary(self, mock_claude):
        from job_hunter.agents.job_discovery import _enrich_with_claude

        jobs = [{"company": "Stripe", "title": "SDE", "location": "Seattle, WA", "jd_text": "Build Spark pipelines at scale."}]
        result = _enrich_with_claude(jobs)

        assert len(result) == 1
        assert result[0]["jd_summary"] != ""
        assert "Stripe" in result[0]["company"]

    @patch("job_hunter.agents.job_discovery.call_claude", return_value=MOCK_CLAUDE_ENRICHMENT)
    def test_updates_h1b_status_from_claude(self, mock_claude):
        from job_hunter.agents.job_discovery import _enrich_with_claude

        jobs = [{"company": "Co", "title": "Role", "location": "Remote", "jd_text": "No mention of sponsorship", "h1b_status": "Not mentioned"}]
        result = _enrich_with_claude(jobs)

        assert result[0]["h1b_status"] == "Confirmed"

    @patch("job_hunter.agents.job_discovery.call_claude", side_effect=RuntimeError("API error"))
    def test_falls_back_on_claude_failure(self, mock_claude):
        from job_hunter.agents.job_discovery import _enrich_with_claude

        jobs = [{"company": "Co", "title": "Role", "location": "Remote", "jd_text": "Some job description text here" * 5}]
        result = _enrich_with_claude(jobs)

        assert len(result) == 1
        assert "jd_summary" in result[0]


class TestAdzunaFetch:
    @patch("job_hunter.agents.job_discovery.config")
    def test_raises_when_no_credentials(self, mock_config):
        from job_hunter.agents.job_discovery import _fetch_from_adzuna

        mock_config.adzuna_app_id = ""
        mock_config.adzuna_api_key = ""

        with pytest.raises(ValueError, match="ADZUNA"):
            _fetch_from_adzuna("Data Engineer", "Seattle")

    @patch("job_hunter.agents.job_discovery.config")
    @patch("requests.get")
    def test_parses_adzuna_response(self, mock_get, mock_config):
        from job_hunter.agents.job_discovery import _fetch_from_adzuna

        mock_config.adzuna_app_id = "fake_id"
        mock_config.adzuna_api_key = "fake_key"
        mock_config.job_criteria.min_salary_usd = 120000

        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {
                    "title": "Senior Data Engineer",
                    "company": {"display_name": "Acme Corp"},
                    "location": {"display_name": "Seattle, WA"},
                    "description": "Build Spark pipelines. H1B sponsorship available.",
                    "redirect_url": "https://example.com/job/1",
                    "salary_min": 150000,
                    "salary_max": 180000,
                }
            ]
        }
        mock_get.return_value = mock_response

        result = _fetch_from_adzuna("Data Engineer", "Seattle", results=1)

        assert len(result) == 1
        assert result[0]["company"] == "Acme Corp"
        assert result[0]["h1b_status"] == "Confirmed"
        assert result[0]["salary_range"] == "$150000–$180000"


class TestAtsScoreDocxReader:
    def test_reads_docx_file(self, tmp_path):
        from job_hunter.agents.ats_scorer import _load_resume_text

        try:
            from docx import Document
            doc = Document()
            doc.add_paragraph("Sneha Bankapalli")
            doc.add_paragraph("Senior Data Engineer with 7 years experience.")
            docx_path = tmp_path / "test_resume.docx"
            doc.save(str(docx_path))

            result = _load_resume_text(str(docx_path))
            assert "Sneha Bankapalli" in result
            assert "Senior Data Engineer" in result
        except ImportError:
            pytest.skip("python-docx not available")

    def test_reads_json_file(self, tmp_path):
        import json
        from job_hunter.agents.ats_scorer import _load_resume_text

        json_path = tmp_path / "resume.json"
        json_path.write_text(json.dumps({"tailored_text": "Resume content here"}))

        result = _load_resume_text(str(json_path))
        assert result == "Resume content here"

    def test_returns_none_for_missing_file(self):
        from job_hunter.agents.ats_scorer import _load_resume_text
        result = _load_resume_text("/nonexistent/path/resume.docx")
        assert result is None
