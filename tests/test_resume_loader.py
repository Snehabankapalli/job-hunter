"""Tests for the resume loader utility."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from job_hunter.utils.resume_loader import resume_to_text, _classify_heading


class TestClassifyHeading:
    def test_experience_variants(self):
        assert _classify_heading("experience") == "experience"
        assert _classify_heading("Work Experience") == "experience"
        assert _classify_heading("Professional Experience") == "experience"

    def test_skills_variants(self):
        assert _classify_heading("Skills") == "skills"
        assert _classify_heading("Technical Skills") == "skills"
        assert _classify_heading("Core Competencies") == "skills"

    def test_unknown_returns_none(self):
        assert _classify_heading("Foobar Section") is None
        assert _classify_heading("") is None

    def test_case_insensitive(self):
        assert _classify_heading("EDUCATION") == "education"
        assert _classify_heading("certifications") == "certifications"


class TestResumeToText:
    def test_includes_all_sections(self):
        resume = {
            "candidate_name": "Sneha Bankapalli",
            "summary": ["Senior Data Engineer with 7 years experience."],
            "experience": ["Built Spark pipelines at SoFi."],
            "skills": ["Python, PySpark, Snowflake"],
        }
        text = resume_to_text(resume)
        assert "Sneha Bankapalli" in text
        assert "SUMMARY" in text
        assert "EXPERIENCE" in text
        assert "SKILLS" in text
        assert "Built Spark pipelines" in text

    def test_empty_sections_omitted(self):
        resume = {
            "candidate_name": "Test Name",
            "summary": ["Summary text"],
            "experience": [],
            "skills": [],
        }
        text = resume_to_text(resume)
        assert "EXPERIENCE" not in text
        assert "SKILLS" not in text

    def test_no_candidate_name_still_works(self):
        resume = {"summary": ["A summary"], "skills": ["Python"]}
        text = resume_to_text(resume)
        assert "SUMMARY" in text


class TestLoadMasterResume:
    def test_loads_from_cache_when_exists(self, tmp_path):
        cache = tmp_path / "master_resume.json"
        data = {"candidate_name": "Sneha", "experience": ["Built things"]}
        cache.write_text(json.dumps(data))

        with patch("job_hunter.utils.resume_loader.MASTER_RESUME_CACHE", cache):
            from job_hunter.utils.resume_loader import load_master_resume
            result = load_master_resume(force_refresh=False)

        assert result["candidate_name"] == "Sneha"

    def test_raises_when_no_resume_and_no_cache(self, tmp_path):
        missing_path = tmp_path / "nonexistent.docx"
        empty_cache = tmp_path / "cache.json"

        with patch("job_hunter.utils.resume_loader.RESUME_PATH", missing_path), \
             patch("job_hunter.utils.resume_loader.MASTER_RESUME_CACHE", empty_cache):
            from job_hunter.utils.resume_loader import load_master_resume
            with pytest.raises(FileNotFoundError):
                load_master_resume(force_refresh=True)
