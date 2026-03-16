"""
Job Discovery Agent — finds H1B-sponsoring jobs matching Sneha's criteria.

Phase 1: Mock data source (for building and testing the pipeline).
Phase 2: Swap in Adzuna API by setting ADZUNA_APP_ID and ADZUNA_API_KEY in .env.
"""

import logging
import uuid
from typing import Any, Dict, List, Optional

from job_hunter.config import config
from job_hunter.utils.claude_client import call_claude
from job_hunter.utils.sheets_client import JobStatus, append_job, get_all_jobs

logger = logging.getLogger(__name__)

# H1B-positive signals in job descriptions
_H1B_POSITIVE_KEYWORDS = [
    "h1b", "h-1b", "visa sponsorship", "sponsor visa", "will sponsor",
    "sponsorship available", "immigration assistance",
]
_H1B_NEGATIVE_KEYWORDS = [
    "no sponsorship", "sponsorship not available", "must be authorized",
    "us citizen only", "citizens only",
]


# ── Mock data (Phase 1) ───────────────────────────────────────────────────────

MOCK_JOBS: List[Dict[str, Any]] = [
    {
        "company": "Stripe",
        "title": "Senior Data Engineer",
        "location": "San Francisco, CA",
        "jd_url": "https://stripe.com/jobs/example-1",
        "jd_text": (
            "We are looking for a Senior Data Engineer to join our data platform team. "
            "You will design and build scalable data pipelines using Apache Spark, Kafka, "
            "and Snowflake. Experience with AWS (EMR, Glue, S3), Python, and SQL required. "
            "PySpark and real-time streaming experience preferred. "
            "We offer H1B visa sponsorship for qualified candidates. Salary: $160k–$200k."
        ),
        "h1b_status": "Confirmed",
        "salary_range": "$160k–$200k",
    },
    {
        "company": "Databricks",
        "title": "Staff Data Engineer",
        "location": "Seattle, WA",
        "jd_url": "https://databricks.com/jobs/example-2",
        "jd_text": (
            "Join Databricks to build data infrastructure at scale. Requirements: "
            "7+ years experience with Spark/PySpark, Snowflake, Python, Scala. "
            "AWS expertise (EMR Serverless, S3, Glue). HIPAA or financial data experience a plus. "
            "Kafka consumer/producer and streaming pipeline experience required. "
            "Visa sponsorship is available. Total comp: $180k–$230k."
        ),
        "h1b_status": "Confirmed",
        "salary_range": "$180k–$230k",
    },
    {
        "company": "Snowflake",
        "title": "Senior Data Engineer — Financial Data",
        "location": "Remote US",
        "jd_url": "https://snowflake.com/jobs/example-3",
        "jd_text": (
            "Build and optimize Snowflake-native data pipelines for financial reporting. "
            "Required: SQL, Python, dbt, data modeling, performance optimization. "
            "Bonus: experience in fintech or HIPAA-regulated environments. "
            "H1B sponsorship available for exceptional candidates. Salary: $150k–$185k."
        ),
        "h1b_status": "Confirmed",
        "salary_range": "$150k–$185k",
    },
    {
        "company": "Airbnb",
        "title": "Data Platform Engineer",
        "location": "San Francisco, CA",
        "jd_url": "https://airbnb.com/jobs/example-4",
        "jd_text": (
            "Build reliable, scalable data infrastructure. "
            "We need engineers experienced in AWS, Spark, Python, and Kafka. "
            "You'll work on batch and real-time pipelines, data quality monitoring, "
            "and cost optimization. No visa sponsorship available at this time."
        ),
        "h1b_status": "Not mentioned",
        "salary_range": "$145k–$175k",
    },
    {
        "company": "LinkedIn",
        "title": "Senior Software Engineer — Data",
        "location": "Seattle, WA",
        "jd_url": "https://linkedin.com/jobs/example-5",
        "jd_text": (
            "Own the design and implementation of large-scale data systems. "
            "Requirements: distributed systems, Kafka, Spark, Python. "
            "Fintech or regulated data experience a plus. "
            "LinkedIn sponsors H1B visas. Competitive compensation $155k–$195k."
        ),
        "h1b_status": "Confirmed",
        "salary_range": "$155k–$195k",
    },
]


# ── H1B heuristic scorer ──────────────────────────────────────────────────────

def _score_h1b(jd_text: str) -> str:
    """Return 'Confirmed', 'Likely', 'Unlikely', or 'Not mentioned' based on JD text."""
    lower = jd_text.lower()
    if any(kw in lower for kw in _H1B_NEGATIVE_KEYWORDS):
        return "Unlikely"
    if any(kw in lower for kw in _H1B_POSITIVE_KEYWORDS):
        return "Confirmed"
    return "Not mentioned"


# ── Adzuna API (Phase 2) ──────────────────────────────────────────────────────

def _fetch_from_adzuna(role: str, location: str, results: int = 10) -> List[Dict[str, Any]]:
    """
    Fetch jobs from the Adzuna API.

    Requires ADZUNA_APP_ID and ADZUNA_API_KEY in .env.
    API docs: https://developer.adzuna.com/
    """
    try:
        import requests
    except ImportError as exc:
        raise ImportError("requests is required: pip install requests") from exc

    if not config.adzuna_app_id or not config.adzuna_api_key:
        raise ValueError("Set ADZUNA_APP_ID and ADZUNA_API_KEY in .env to use Adzuna.")

    url = (
        f"https://api.adzuna.com/v1/api/jobs/us/search/1"
        f"?app_id={config.adzuna_app_id}"
        f"&app_key={config.adzuna_api_key}"
        f"&results_per_page={results}"
        f"&what={role.replace(' ', '+')}"
        f"&where={location.replace(' ', '+')}"
        f"&salary_min={config.job_criteria.min_salary_usd}"
        f"&content-type=application/json"
    )

    import requests
    response = requests.get(url, timeout=15)
    response.raise_for_status()
    data = response.json()

    jobs = []
    for item in data.get("results", []):
        jd_text = item.get("description", "")
        jobs.append({
            "company": item.get("company", {}).get("display_name", "Unknown"),
            "title": item.get("title", role),
            "location": item.get("location", {}).get("display_name", location),
            "jd_url": item.get("redirect_url", ""),
            "jd_text": jd_text,
            "h1b_status": _score_h1b(jd_text),
            "salary_range": (
                f"${item.get('salary_min', '?')}–${item.get('salary_max', '?')}"
                if item.get("salary_min") else "Not listed"
            ),
        })
    return jobs


# ── Claude enrichment ─────────────────────────────────────────────────────────

def _enrich_with_claude(jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Ask Claude to summarize each JD and verify H1B signals.
    Returns enriched jobs with a `jd_summary` field.
    """
    enriched = []
    for job in jobs:
        prompt = f"""You are a job-hunting AI assistant.

Analyze this job description and provide a short structured summary.

Company: {job['company']}
Title: {job['title']}
Location: {job['location']}
Job Description:
{job['jd_text'][:3000]}

Respond in this exact format:
SUMMARY: <2–3 sentence summary of the role and key requirements>
H1B_STATUS: <Confirmed / Likely / Unlikely / Not mentioned>
KEY_SKILLS: <comma-separated list of top 8 technical skills required>
SALARY: <salary range if mentioned, else "Not listed">
"""
        try:
            response = call_claude(prompt, max_tokens=512)
            lines = {
                line.split(":", 1)[0].strip(): line.split(":", 1)[1].strip()
                for line in response.strip().splitlines()
                if ":" in line
            }
            job["jd_summary"] = lines.get("SUMMARY", "")
            job["h1b_status"] = lines.get("H1B_STATUS", job.get("h1b_status", "Not mentioned"))
            job["key_skills"] = lines.get("KEY_SKILLS", "")
            if lines.get("SALARY") and lines["SALARY"] != "Not listed":
                job["salary_range"] = lines["SALARY"]
        except Exception as exc:
            logger.warning("Claude enrichment failed for %s @ %s: %s", job["title"], job["company"], exc)
            job["jd_summary"] = job["jd_text"][:200]

        enriched.append(job)
    return enriched


# ── Deduplication ─────────────────────────────────────────────────────────────

def _deduplicate(new_jobs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove jobs already in the tracker (matched by company + title)."""
    existing = get_all_jobs()
    seen = {(j["company"].lower(), j["title"].lower()) for j in existing}
    return [
        j for j in new_jobs
        if (j["company"].lower(), j["title"].lower()) not in seen
    ]


# ── Public API ────────────────────────────────────────────────────────────────

def run(use_mock: bool = True, enrich: bool = True) -> List[Dict[str, Any]]:
    """
    Discover new jobs and write them to Google Sheets.

    Args:
        use_mock: Use mock data instead of Adzuna (Phase 1 default).
        enrich: Run Claude enrichment on each job.

    Returns:
        List of newly added job records.
    """
    criteria = config.job_criteria
    raw_jobs: List[Dict[str, Any]] = []

    if use_mock or not (config.adzuna_app_id and config.adzuna_api_key):
        logger.info("Using mock job data (Phase 1 mode)")
        raw_jobs = MOCK_JOBS.copy()
    else:
        logger.info("Fetching jobs from Adzuna API")
        for role in criteria.roles[:3]:  # limit API calls
            for location in criteria.locations[:3]:
                try:
                    batch = _fetch_from_adzuna(role, location)
                    raw_jobs.extend(batch)
                    logger.info("Adzuna: %d jobs for '%s' in '%s'", len(batch), role, location)
                except Exception as exc:
                    logger.error("Adzuna fetch failed for %s/%s: %s", role, location, exc)

    # Filter to H1B-friendly only
    if criteria.require_h1b_sponsorship:
        raw_jobs = [j for j in raw_jobs if j.get("h1b_status") != "Unlikely"]

    # Deduplicate against existing tracker
    new_jobs = _deduplicate(raw_jobs)
    logger.info("%d new jobs after deduplication (from %d raw)", len(new_jobs), len(raw_jobs))

    if not new_jobs:
        logger.info("No new jobs to add today.")
        return []

    # Claude enrichment
    if enrich:
        logger.info("Enriching %d jobs with Claude…", len(new_jobs))
        new_jobs = _enrich_with_claude(new_jobs)

    # Write to Google Sheets
    added = []
    for job in new_jobs:
        record = {
            "job_id": str(uuid.uuid4())[:8],
            "company": job["company"],
            "title": job["title"],
            "location": job["location"],
            "jd_url": job.get("jd_url", ""),
            "h1b_status": job.get("h1b_status", "Not mentioned"),
            "resume_version": "",
            "ats_score": "",
            "applied_date": "",
            "status": JobStatus.NEW,
            "follow_up_date": "",
            "notes": job.get("jd_summary", "")[:300],
        }
        # Attach raw JD text for downstream agents
        record["_jd_text"] = job.get("jd_text", "")
        record["_key_skills"] = job.get("key_skills", "")

        append_job({k: v for k, v in record.items() if not k.startswith("_")})
        added.append(record)

    logger.info("Job Discovery complete. Added %d new jobs to tracker.", len(added))
    return added
