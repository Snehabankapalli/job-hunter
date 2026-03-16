"""Tests for .docx generation and parsing (python-docx dependent)."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def sample_resume_text():
    return """Sneha Bankapalli
Senior Data Engineer | sneha@example.com

SUMMARY
  Results-driven Senior Data Engineer with 7+ years experience.

EXPERIENCE
  • Built Spark pipelines at SoFi processing 10M events/day.
  • Optimized PySpark jobs on AWS EMR, reducing runtime by 40%.

SKILLS
  Python, PySpark, Snowflake, Kafka, AWS EMR

EDUCATION
  MS Information Technology — Valparaiso University
"""


class TestSaveAsDocx:
    def test_creates_valid_docx(self, tmp_path, sample_resume_text):
        try:
            from docx import Document
        except ImportError:
            pytest.skip("python-docx not available")

        from job_hunter.agents.resume_tailor import _save_as_docx

        output = tmp_path / "test_resume.docx"
        _save_as_docx(sample_resume_text, output)

        assert output.exists()
        doc = Document(str(output))
        full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        assert "Sneha Bankapalli" in full_text

    def test_creates_parent_directories(self, tmp_path, sample_resume_text):
        try:
            from docx import Document
        except ImportError:
            pytest.skip("python-docx not available")

        from job_hunter.agents.resume_tailor import _save_as_docx

        nested = tmp_path / "deep" / "path" / "resume.docx"
        _save_as_docx(sample_resume_text, nested)
        assert nested.exists()

    def test_handles_empty_lines(self, tmp_path):
        try:
            from docx import Document
        except ImportError:
            pytest.skip("python-docx not available")

        from job_hunter.agents.resume_tailor import _save_as_docx

        output = tmp_path / "sparse.docx"
        _save_as_docx("Name\n\n\nSKILLS\n  Python\n", output)
        assert output.exists()


class TestParseDocx:
    def test_parses_sections_from_docx(self, tmp_path):
        try:
            from docx import Document
        except ImportError:
            pytest.skip("python-docx not available")

        from job_hunter.utils.resume_loader import _parse_docx

        # Create a minimal test resume
        doc = Document()
        doc.add_paragraph("Test Candidate")
        doc.add_paragraph("Experience")
        doc.add_paragraph("Built Spark pipelines at Company A.")
        doc.add_paragraph("Skills")
        doc.add_paragraph("Python, PySpark, Snowflake")
        docx_path = tmp_path / "test.docx"
        doc.save(str(docx_path))

        result = _parse_docx(docx_path)

        assert result.get("candidate_name") == "Test Candidate"
        assert "experience" in result or "other" in result

    def test_load_master_resume_creates_cache(self, tmp_path):
        try:
            from docx import Document
        except ImportError:
            pytest.skip("python-docx not available")

        from job_hunter.utils.resume_loader import load_master_resume

        doc = Document()
        doc.add_paragraph("Cache Test Candidate")
        doc.add_paragraph("Skills")
        doc.add_paragraph("Python")
        docx_path = tmp_path / "resume.docx"
        doc.save(str(docx_path))
        cache_path = tmp_path / "cache.json"

        with __import__("unittest.mock", fromlist=["patch"]).patch("job_hunter.utils.resume_loader.RESUME_PATH", docx_path), \
             __import__("unittest.mock", fromlist=["patch"]).patch("job_hunter.utils.resume_loader.MASTER_RESUME_CACHE", cache_path):
            result = load_master_resume(force_refresh=True)

        assert cache_path.exists()
        cached = json.loads(cache_path.read_text())
        assert cached.get("candidate_name") == "Cache Test Candidate"
