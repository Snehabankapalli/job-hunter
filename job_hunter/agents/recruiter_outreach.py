"""
Recruiter Outreach Agent — generates professional LinkedIn messages for each job.

Output: ready-to-paste .txt files saved in output/outreach/.
NOT auto-sent (respects LinkedIn ToS). Copy and send manually.
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional

from job_hunter.config import OUTPUT_DIR
from job_hunter.utils.claude_client import call_claude
from job_hunter.utils.resume_loader import load_master_resume
from job_hunter.utils.sheets_client import JobStatus, update_job

logger = logging.getLogger(__name__)

OUTREACH_DIR = OUTPUT_DIR / "outreach"
OUTREACH_DIR.mkdir(parents=True, exist_ok=True)

# Sneha's positioning — pulled from CLAUDE.md
_CANDIDATE_PROFILE = """
Name: Sneha Bankapalli
Title: Senior Data Engineer (7+ years)
Key Skills: AWS (EMR Serverless, Glue, S3), Apache Spark/PySpark, Snowflake, Kafka, Python, Scala, SQL
Background: Fintech (SoFi), Healthcare/HIPAA (Optum/UHG), Telecom (T-Mobile), Banking
Specialties: Production-grade batch + real-time streaming pipelines, performance optimization, cost reduction
Visa: Requires H1B sponsorship
"""

_LINKEDIN_MESSAGE_PROMPT = """You are a professional recruiter messaging assistant.

Candidate Profile:
{candidate_profile}

Target Job:
- Company: {company}
- Role: {title}
- Location: {location}

Task:
Write a short, professional LinkedIn message to a recruiter or employee at {company}.

Requirements:
- Mention 2–3 specific skills relevant to this company/role.
- Express genuine interest in the company and this specific role.
- Politely ask if they are hiring and open to H1B sponsorship.
- Keep it under 100 words.
- End professionally.
- DO NOT use generic phrases like "I hope this message finds you well".
- Sound like a confident senior engineer, not a desperate applicant.

Output ONLY the message text — no subject line, no preamble.
"""

_COVER_LETTER_PROMPT = """You are an expert career coach writing cover letters for senior data engineers.

Candidate Profile:
{candidate_profile}

Job Description:
{jd_text}

Company: {company}
Role: {title}

Write a concise, compelling cover letter (3 short paragraphs, max 250 words):
1. Opening: Why this company + role specifically (show research).
2. Middle: 2–3 specific achievements that directly match their needs. Use numbers.
3. Close: Confident call to action. Mention H1B sponsorship requirement naturally.

Start with "Dear Hiring Team," — no preamble.
"""


def generate_linkedin_message(
    job_id: str,
    company: str,
    title: str,
    location: str,
) -> Optional[str]:
    """
    Generate a LinkedIn recruiter message for a specific job.

    Args:
        job_id: Tracker job ID.
        company: Company name.
        title: Job title.
        location: Job location.

    Returns:
        Message text, or None on failure.
    """
    prompt = _LINKEDIN_MESSAGE_PROMPT.format(
        candidate_profile=_CANDIDATE_PROFILE.strip(),
        company=company,
        title=title,
        location=location,
    )

    try:
        message = call_claude(prompt, max_tokens=300)
    except Exception as exc:
        logger.error("Claude failed for LinkedIn message, job %s: %s", job_id, exc)
        return None

    # Save to file
    output_path = OUTREACH_DIR / f"{job_id}_linkedin_msg.txt"
    output_path.write_text(
        f"=== LinkedIn Message: {title} @ {company} ===\n\n{message.strip()}\n",
        encoding="utf-8",
    )
    logger.info("LinkedIn message saved: %s", output_path)
    return message.strip()


def generate_cover_letter(
    job_id: str,
    company: str,
    title: str,
    jd_text: str,
) -> Optional[str]:
    """
    Generate a tailored cover letter for a job application.

    Args:
        job_id: Tracker job ID.
        company: Company name.
        title: Job title.
        jd_text: Full job description text.

    Returns:
        Cover letter text, or None on failure.
    """
    prompt = _COVER_LETTER_PROMPT.format(
        candidate_profile=_CANDIDATE_PROFILE.strip(),
        jd_text=jd_text[:3000],
        company=company,
        title=title,
    )

    try:
        letter = call_claude(prompt, max_tokens=800)
    except Exception as exc:
        logger.error("Claude failed for cover letter, job %s: %s", job_id, exc)
        return None

    output_path = OUTREACH_DIR / f"{job_id}_cover_letter.txt"
    output_path.write_text(
        f"=== Cover Letter: {title} @ {company} ===\n\n{letter.strip()}\n",
        encoding="utf-8",
    )
    logger.info("Cover letter saved: %s", output_path)
    return letter.strip()


def run(jobs: List[Dict]) -> List[Dict]:
    """
    Generate LinkedIn messages and cover letters for all READY_TO_APPLY jobs.

    Args:
        jobs: List of job dicts with job_id, company, title, location, _jd_text.

    Returns:
        Jobs enriched with `linkedin_msg_path` and `cover_letter_path`.
    """
    for job in jobs:
        job_id = job.get("job_id", "")
        company = job.get("company", "")
        title = job.get("title", "")
        location = job.get("location", "")
        jd_text = job.get("_jd_text", job.get("notes", ""))

        # LinkedIn message
        msg = generate_linkedin_message(job_id, company, title, location)
        job["linkedin_msg_path"] = str(OUTREACH_DIR / f"{job_id}_linkedin_msg.txt") if msg else None

        # Cover letter (only if JD text available)
        if jd_text:
            letter = generate_cover_letter(job_id, company, title, jd_text)
            job["cover_letter_path"] = str(OUTREACH_DIR / f"{job_id}_cover_letter.txt") if letter else None
        else:
            job["cover_letter_path"] = None

        # Update tracker
        update_job(job_id, {
            "status": JobStatus.READY_TO_APPLY,
            "notes": f"LinkedIn msg + cover letter ready. ATS: {job.get('ats_score', '?')}/100",
        })

    return jobs
