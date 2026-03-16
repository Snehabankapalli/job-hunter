"""
ATS Scoring Agent — scores a tailored resume against a job description.

Scoring logic:
1. Claude acts as an ATS system and returns a 0–100 match score.
2. If score < threshold (default 80), the resume is re-tailored with gap feedback.
3. Score and status are written back to Google Sheets.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from job_hunter.config import config
from job_hunter.utils.claude_client import call_claude
from job_hunter.utils.sheets_client import JobStatus, update_job

logger = logging.getLogger(__name__)

_SCORING_PROMPT = """Act as an Applicant Tracking System (ATS) that scores resumes.

Job Description:
{jd_text}

Candidate Resume:
{resume_text}

Tasks:
1. Give a keyword match score from 0–100.
2. List the top 5 missing keywords or skills that hurt the score.
3. List the top 5 matched keywords that helped the score.
4. Suggest 2–3 specific edits to improve the score.
5. If the score is below 80, provide a revised summary section only (not the full resume).

Respond in this EXACT JSON format — no markdown, no extra text:
{{
  "score": <integer 0-100>,
  "matched_keywords": ["kw1", "kw2", ...],
  "missing_keywords": ["kw1", "kw2", ...],
  "suggestions": ["suggestion 1", "suggestion 2", ...],
  "revised_summary": "<revised summary if score < 80, else empty string>"
}}
"""


def _load_resume_text(resume_path: str) -> Optional[str]:
    """Read resume text from a .docx or .json file."""
    path = Path(resume_path)
    if not path.exists():
        logger.error("Resume file not found: %s", resume_path)
        return None

    if path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data.get("tailored_text", "")

    if path.suffix == ".docx":
        try:
            from docx import Document
            doc = Document(str(path))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except ImportError:
            logger.error("python-docx required to read .docx files")
            return None

    # Plain text fallback
    return path.read_text(encoding="utf-8")


def score_resume(
    job_id: str,
    jd_text: str,
    resume_path: str,
) -> Tuple[int, Dict]:
    """
    Score a tailored resume against a job description.

    Args:
        job_id: Tracker job ID.
        jd_text: Full job description text.
        resume_path: Path to tailored resume file (.docx or .json).

    Returns:
        Tuple of (score: int, details: dict with matched/missing keywords, suggestions).
    """
    resume_text = _load_resume_text(resume_path)
    if not resume_text:
        logger.error("Cannot score job %s — resume text unavailable", job_id)
        return 0, {"error": "Resume text unavailable"}

    prompt = _SCORING_PROMPT.format(
        jd_text=jd_text[:4000],
        resume_text=resume_text[:5000],
    )

    response = call_claude(prompt, max_tokens=1024)

    try:
        clean = response.strip().strip("`").replace("json\n", "").strip()
        details = json.loads(clean)
        score = int(details.get("score", 0))
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("Could not parse ATS score JSON for job %s: %s", job_id, exc)
        # Try to extract score from raw text as fallback
        import re
        match = re.search(r'"score"\s*:\s*(\d+)', response)
        score = int(match.group(1)) if match else 0
        details = {"raw_response": response, "score": score}

    logger.info("ATS score for job %s: %d/100", job_id, score)
    return score, details


def run(
    jobs: List[Dict],
    retry_tailor_on_fail: bool = True,
) -> List[Dict]:
    """
    Score resumes for a list of jobs and update the tracker.

    Args:
        jobs: List of job dicts with `job_id`, `_jd_text`, `resume_path`.
        retry_tailor_on_fail: Re-tailor and re-score if score < threshold.

    Returns:
        Jobs enriched with `ats_score` and `ats_details`.
    """
    from job_hunter.agents import resume_tailor  # avoid circular import at module level

    threshold = config.ats_pass_threshold
    results = []

    for job in jobs:
        job_id = job.get("job_id", "")
        jd_text = job.get("_jd_text", job.get("notes", ""))
        resume_path = job.get("resume_path", "")

        if not resume_path:
            logger.warning("No resume path for job %s — skipping ATS scoring", job_id)
            job["ats_score"] = 0
            results.append(job)
            continue

        score, details = score_resume(job_id, jd_text, resume_path)

        # Retry loop: re-tailor with gap feedback if score too low
        if score < threshold and retry_tailor_on_fail:
            missing = details.get("missing_keywords", [])
            suggestions = details.get("suggestions", [])
            logger.info(
                "Score %d < %d for job %s. Re-tailoring with feedback: %s",
                score, threshold, job_id, missing
            )

            # Inject gap feedback into the JD text for re-tailoring
            augmented_jd = (
                f"{jd_text}\n\n"
                f"[ATS FEEDBACK — MUST incorporate these missing keywords: {', '.join(missing)}]\n"
                f"[Suggestions: {'; '.join(suggestions)}]"
            )
            new_path = resume_tailor.tailor_resume(
                job_id, augmented_jd, force_refresh=True
            )
            if new_path:
                score, details = score_resume(job_id, jd_text, str(new_path))
                job["resume_path"] = str(new_path)

        job["ats_score"] = score
        job["ats_details"] = details

        # Determine status
        if score >= threshold:
            new_status = JobStatus.READY_TO_APPLY
        else:
            new_status = JobStatus.TAILORING  # needs manual review

        update_job(job_id, {
            "ats_score": str(score),
            "resume_version": job.get("resume_path", ""),
            "status": new_status,
            "notes": f"ATS: {score}/100 | Missing: {', '.join(details.get('missing_keywords', [])[:3])}",
        })

        results.append(job)

    return results
