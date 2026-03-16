"""
Parse Sneha's master resume .docx into a structured dict and cache as JSON.

Sections detected heuristically by heading text. Falls back gracefully if
python-docx is unavailable (e.g. in CI) by loading from the JSON cache.
"""

import json
import logging
import re
from pathlib import Path
from typing import Dict, List

from job_hunter.config import RESUME_PATH, MASTER_RESUME_CACHE

logger = logging.getLogger(__name__)

# Headings that signal a new section (case-insensitive match)
_SECTION_HEADINGS = {
    "summary": "summary",
    "objective": "summary",
    "professional summary": "summary",
    "experience": "experience",
    "work experience": "experience",
    "professional experience": "experience",
    "skills": "skills",
    "technical skills": "skills",
    "core competencies": "skills",
    "education": "education",
    "certifications": "certifications",
    "certification": "certifications",
    "projects": "projects",
    "project": "projects",
}


def _classify_heading(text: str) -> str | None:
    """Return canonical section name or None if text is not a heading."""
    return _SECTION_HEADINGS.get(text.strip().lower())


def _parse_docx(path: Path) -> Dict:
    """Extract structured sections from a .docx resume file."""
    try:
        from docx import Document  # type: ignore
    except ImportError as exc:
        raise ImportError("python-docx is required to parse the resume: pip install python-docx") from exc

    doc = Document(str(path))
    resume: Dict[str, List[str]] = {
        "summary": [],
        "experience": [],
        "skills": [],
        "education": [],
        "certifications": [],
        "projects": [],
        "other": [],
    }

    current_section = "other"
    candidate_name = ""

    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        if not text:
            continue

        # First non-empty paragraph is likely the name
        if not candidate_name and i < 5:
            candidate_name = text
            continue

        section = _classify_heading(text)
        if section:
            current_section = section
            continue

        resume[current_section].append(text)

    # Clean up empty sections
    resume = {k: v for k, v in resume.items() if v}
    resume["candidate_name"] = candidate_name
    resume["source_path"] = str(path)
    return resume


def load_master_resume(force_refresh: bool = False) -> Dict:
    """
    Load the master resume, using a JSON cache to avoid re-parsing.

    Args:
        force_refresh: Re-parse the .docx even if cache exists.

    Returns:
        Structured resume dict with sections as lists of strings.
    """
    MASTER_RESUME_CACHE.parent.mkdir(parents=True, exist_ok=True)

    if not force_refresh and MASTER_RESUME_CACHE.exists():
        logger.info("Loading cached resume from %s", MASTER_RESUME_CACHE)
        return json.loads(MASTER_RESUME_CACHE.read_text(encoding="utf-8"))

    if not RESUME_PATH.exists():
        raise FileNotFoundError(
            f"Resume not found at {RESUME_PATH}. "
            "Set RESUME_PATH in your .env or update config/settings.py."
        )

    logger.info("Parsing resume from %s", RESUME_PATH)
    resume = _parse_docx(RESUME_PATH)

    MASTER_RESUME_CACHE.write_text(
        json.dumps(resume, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    logger.info("Resume cached to %s", MASTER_RESUME_CACHE)
    return resume


def resume_to_text(resume: Dict) -> str:
    """Flatten resume dict to plain text for feeding into prompts."""
    lines: List[str] = []

    if name := resume.get("candidate_name"):
        lines.append(name)
        lines.append("")

    section_order = ["summary", "experience", "skills", "education", "certifications", "projects", "other"]
    for section in section_order:
        bullets = resume.get(section)
        if not bullets:
            continue
        lines.append(section.upper())
        lines.extend(f"  {b}" for b in bullets)
        lines.append("")

    return "\n".join(lines)
