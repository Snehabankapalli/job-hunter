"""
Resume Tailoring Agent — rewrites resume bullets to match a specific JD.

For each job:
1. Extracts top 15–20 ATS keywords from the JD via Claude.
2. Rewrites resume bullets to naturally include those keywords.
3. Saves the tailored resume as both JSON and .docx.
4. Updates the tracker with the resume version path.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

from job_hunter.config import OUTPUT_DIR, config
from job_hunter.utils.claude_client import call_claude
from job_hunter.utils.resume_loader import load_master_resume, resume_to_text
from job_hunter.utils.sheets_client import JobStatus, update_job

logger = logging.getLogger(__name__)

RESUMES_DIR = OUTPUT_DIR / "resumes"
RESUMES_DIR.mkdir(parents=True, exist_ok=True)


# ── Prompt templates ──────────────────────────────────────────────────────────

_KEYWORD_EXTRACTION_PROMPT = """You are an expert ATS resume optimizer.

Analyze this job description and extract the top 15–20 keywords and skills that an ATS \
system would search for.

Job Description:
{jd_text}

Respond with ONLY a JSON array of strings — no explanation, no markdown.
Example: ["Apache Spark", "PySpark", "Snowflake", "AWS EMR", "Python"]
"""

_TAILORING_PROMPT = """You are an expert ATS resume optimizer with 10 years of experience \
placing senior data engineers at top tech companies.

Job Description:
{jd_text}

Target ATS Keywords to incorporate:
{keywords}

Candidate Master Resume:
{resume_text}

Tasks:
1. Rewrite the experience bullets to naturally incorporate the target keywords.
2. Use strong action verbs (Built, Designed, Optimized, Delivered, Reduced, Increased).
3. Add measurable results where possible (e.g., "reduced query time by 40%").
4. Preserve ATS-friendly formatting — no tables, no graphics, plain text only.
5. Remove skills/experience clearly irrelevant to this specific role.
6. Keep the summary section concise and role-specific.

Output the FULL tailored resume as plain text, ready to submit.
Start directly with the candidate's name — no preamble.
"""


# ── DOCX renderer ─────────────────────────────────────────────────────────────

def _save_as_docx(text: str, output_path: Path) -> None:
    """
    Save resume text as an ATS-safe .docx file.

    Uses a minimal Word document with standard fonts and no headers/footers.
    """
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError as exc:
        raise ImportError("python-docx is required: pip install python-docx") from exc

    doc = Document()

    # Remove default styles that break ATS
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # Remove all margins to be generous with space
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Pt(36)
    section.left_margin = section.right_margin = Pt(54)

    lines = text.split("\n")
    is_first_line = True

    for line in lines:
        stripped = line.strip()
        if not stripped:
            doc.add_paragraph("")
            continue

        para = doc.add_paragraph()

        # First non-empty line = candidate name (larger, bold)
        if is_first_line:
            run = para.add_run(stripped)
            run.bold = True
            run.font.size = Pt(16)
            is_first_line = False
            continue

        # ALL CAPS short lines = section headings
        if stripped.isupper() and len(stripped) < 40:
            run = para.add_run(stripped)
            run.bold = True
            run.font.size = Pt(12)
            para.paragraph_format.space_before = Pt(8)
            para.paragraph_format.space_after = Pt(2)
            continue

        # Bullet points
        if stripped.startswith(("•", "-", "*")):
            para.style = doc.styles["List Bullet"]
            para.add_run(stripped.lstrip("•-* "))
            continue

        para.add_run(stripped)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    logger.info("Saved .docx resume to %s", output_path)


# ── Public API ────────────────────────────────────────────────────────────────

def extract_keywords(jd_text: str) -> List[str]:
    """Use Claude to extract top ATS keywords from a job description."""
    prompt = _KEYWORD_EXTRACTION_PROMPT.format(jd_text=jd_text[:4000])
    response = call_claude(prompt, max_tokens=512)

    try:
        # Strip any accidental markdown fencing
        clean = response.strip().strip("`").replace("json\n", "").strip()
        keywords = json.loads(clean)
        if isinstance(keywords, list):
            return [str(k) for k in keywords[:20]]
    except json.JSONDecodeError:
        logger.warning("Could not parse keyword JSON, falling back to line split")
        return [line.strip().strip('",') for line in response.splitlines() if line.strip()]

    return []


def tailor_resume(
    job_id: str,
    jd_text: str,
    force_refresh: bool = False,
) -> Optional[Path]:
    """
    Generate a tailored resume for a specific job and save it as .docx.

    Args:
        job_id: Tracker job ID (used for file naming).
        jd_text: Full job description text.
        force_refresh: Re-tailor even if a version already exists.

    Returns:
        Path to the saved .docx file, or None on failure.
    """
    docx_path = RESUMES_DIR / f"resume_{job_id}.docx"
    json_path = RESUMES_DIR / f"resume_{job_id}.json"

    if not force_refresh and docx_path.exists():
        logger.info("Resume already tailored for job %s, skipping.", job_id)
        return docx_path

    # Load master resume
    try:
        master = load_master_resume()
        resume_text = resume_to_text(master)
    except Exception as exc:
        logger.error("Failed to load master resume: %s", exc)
        return None

    # Extract keywords
    logger.info("Extracting ATS keywords for job %s…", job_id)
    keywords = extract_keywords(jd_text)
    logger.info("Keywords: %s", keywords)

    # Tailor via Claude
    logger.info("Tailoring resume for job %s…", job_id)
    prompt = _TAILORING_PROMPT.format(
        jd_text=jd_text[:4000],
        keywords=", ".join(keywords),
        resume_text=resume_text[:6000],
    )
    tailored_text = call_claude(prompt, max_tokens=3000)

    # Save JSON version
    payload = {
        "job_id": job_id,
        "keywords": keywords,
        "tailored_text": tailored_text,
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # Save .docx version
    _save_as_docx(tailored_text, docx_path)

    # Update tracker
    update_job(job_id, {
        "resume_version": str(docx_path),
        "status": JobStatus.TAILORING,
    })

    return docx_path


def run(jobs: List[Dict]) -> List[Dict]:
    """
    Tailor resumes for a list of job records from the discovery agent.

    Args:
        jobs: List of job dicts with at least `job_id` and `_jd_text`.

    Returns:
        Jobs with `resume_path` added.
    """
    results = []
    for job in jobs:
        job_id = job.get("job_id", "")
        jd_text = job.get("_jd_text", job.get("notes", ""))

        if not jd_text:
            logger.warning("No JD text for job %s — skipping tailoring", job_id)
            job["resume_path"] = None
            results.append(job)
            continue

        path = tailor_resume(job_id, jd_text)
        job["resume_path"] = str(path) if path else None
        results.append(job)

    return results
