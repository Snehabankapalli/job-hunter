"""
Follow-up Tracker Agent — monitors application pipeline and generates follow-up messages.

Runs daily. Scans for:
  - APPLIED jobs with no response after N days → generate follow-up message
  - READY_TO_APPLY jobs older than 2 days → nudge to apply
  - OUTREACH_SENT jobs → check if reply received
"""

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List, Optional

from job_hunter.config import OUTPUT_DIR, config
from job_hunter.utils.claude_client import call_claude
from job_hunter.utils.sheets_client import (
    JobStatus,
    get_all_jobs,
    get_stale_applications,
    update_job,
)

logger = logging.getLogger(__name__)

FOLLOWUPS_DIR = OUTPUT_DIR / "followups"
FOLLOWUPS_DIR.mkdir(parents=True, exist_ok=True)

_CANDIDATE_NAME = "Sneha Bankapalli"
_CANDIDATE_TITLE = "Senior Data Engineer"

_FOLLOWUP_EMAIL_PROMPT = """You are a professional job application coach.

Write a short, polite follow-up email for a job application with no response.

Details:
- Candidate: {candidate_name}, {candidate_title}
- Company: {company}
- Role: {title}
- Applied: {applied_date} ({days_since} days ago)

Requirements:
- Subject line included at the top
- Keep the body under 80 words
- Polite and confident — not desperate
- Reiterate genuine interest in the company specifically
- Do NOT say "I was just checking in" — be more direct
- End with a clear call to action

Format:
Subject: <subject line>

<email body>
"""

_FOLLOWUP_LINKEDIN_PROMPT = """You are a professional job search coach.

Write a brief LinkedIn follow-up message (under 60 words) for:
- Candidate: {candidate_name}, {candidate_title}
- Company: {company}
- Role: {title}
- Applied {days_since} days ago with no response

Be direct, warm, and professional. Ask if there's an update on the role.
Output ONLY the message — no preamble.
"""


def _days_since(date_str: str) -> Optional[int]:
    """Return number of days since the given date string (YYYY-MM-DD)."""
    try:
        applied = datetime.strptime(date_str, "%Y-%m-%d").date()
        return (date.today() - applied).days
    except ValueError:
        return None


def generate_followup(job: Dict) -> Optional[Dict[str, str]]:
    """
    Generate email and LinkedIn follow-up messages for a stale application.

    Args:
        job: Job record dict from Google Sheets.

    Returns:
        Dict with `email` and `linkedin` message texts, or None on failure.
    """
    job_id = job.get("job_id", "")
    company = job.get("company", "")
    title = job.get("title", "")
    applied_date = job.get("applied_date", "")
    days_since = _days_since(applied_date) or config.follow_up_after_days

    email_prompt = _FOLLOWUP_EMAIL_PROMPT.format(
        candidate_name=_CANDIDATE_NAME,
        candidate_title=_CANDIDATE_TITLE,
        company=company,
        title=title,
        applied_date=applied_date,
        days_since=days_since,
    )

    linkedin_prompt = _FOLLOWUP_LINKEDIN_PROMPT.format(
        candidate_name=_CANDIDATE_NAME,
        candidate_title=_CANDIDATE_TITLE,
        company=company,
        title=title,
        days_since=days_since,
    )

    try:
        email_text = call_claude(email_prompt, max_tokens=400)
        linkedin_text = call_claude(linkedin_prompt, max_tokens=200)
    except Exception as exc:
        logger.error("Claude failed generating follow-up for job %s: %s", job_id, exc)
        return None

    # Save to files
    output_path = FOLLOWUPS_DIR / f"{job_id}_followup.txt"
    content = (
        f"=== Follow-up: {title} @ {company} ===\n"
        f"Applied: {applied_date} ({days_since} days ago)\n\n"
        f"--- EMAIL ---\n{email_text.strip()}\n\n"
        f"--- LINKEDIN ---\n{linkedin_text.strip()}\n"
    )
    output_path.write_text(content, encoding="utf-8")
    logger.info("Follow-up saved: %s", output_path)

    return {
        "email": email_text.strip(),
        "linkedin": linkedin_text.strip(),
        "path": str(output_path),
    }


def run() -> Dict[str, List]:
    """
    Daily follow-up check. Generates messages for stale applications.

    Returns:
        Summary dict: {"stale_applications": [...], "followups_generated": int}
    """
    today_str = date.today().isoformat()
    stale = get_stale_applications(after_days=config.follow_up_after_days)

    if not stale:
        logger.info("No stale applications to follow up on today.")

    followups_generated = 0
    for job in stale:
        job_id = job.get("job_id", "")
        existing_followup_date = job.get("follow_up_date", "")

        # Don't re-generate if already followed up today
        if existing_followup_date == today_str:
            logger.info("Job %s already followed up today, skipping.", job_id)
            continue

        messages = generate_followup(job)
        if messages:
            update_job(job_id, {
                "follow_up_date": today_str,
                "status": JobStatus.FOLLOW_UP_SENT,
                "notes": f"Follow-up generated {today_str}. Check output/followups/{job_id}_followup.txt",
            })
            followups_generated += 1

    # Nudge on READY_TO_APPLY jobs > 2 days old
    all_jobs = get_all_jobs()
    overdue_to_apply = [
        j for j in all_jobs
        if j.get("status") == JobStatus.READY_TO_APPLY
        and j.get("applied_date") == ""
        and _days_since(j.get("follow_up_date", today_str)) is not None
        and (_days_since(j.get("follow_up_date", today_str)) or 0) > 2
    ]

    if overdue_to_apply:
        logger.warning(
            "%d jobs are READY_TO_APPLY but haven't been submitted: %s",
            len(overdue_to_apply),
            [f"{j['title']} @ {j['company']}" for j in overdue_to_apply],
        )

    return {
        "stale_applications": stale,
        "followups_generated": followups_generated,
        "overdue_to_apply": overdue_to_apply,
    }
