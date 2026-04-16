"""
Google Sheets client for job application tracking.

Authentication (in priority order):
  1. Service account JSON — set GOOGLE_SHEETS_CREDENTIALS_PATH in .env
  2. Application Default Credentials — run `gcloud auth application-default login`

Schema (columns A–L):
  job_id | company | title | location | jd_url | h1b_status | resume_version
  ats_score | applied_date | status | follow_up_date | notes
"""

import logging
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from job_hunter.config import config

logger = logging.getLogger(__name__)

# Column definitions — order matters, matches the sheet header row
COLUMNS = [
    "job_id",
    "company",
    "title",
    "location",
    "jd_url",
    "h1b_status",
    "resume_version",
    "ats_score",
    "applied_date",
    "status",
    "follow_up_date",
    "notes",
]

# Valid status values
class JobStatus:
    NEW = "NEW"
    TAILORING = "TAILORING"
    READY_TO_APPLY = "READY_TO_APPLY"
    APPLIED = "APPLIED"
    OUTREACH_SENT = "OUTREACH_SENT"
    FOLLOW_UP_SENT = "FOLLOW_UP_SENT"
    INTERVIEWING = "INTERVIEWING"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    SKIPPED = "SKIPPED"


def _get_client():
    """
    Lazy-import gspread and authenticate.

    Tries service account JSON first; falls back to Application Default
    Credentials (set up via `gcloud auth application-default login`).
    """
    try:
        import gspread
        from google.oauth2.service_account import Credentials
        from google.auth import default as google_auth_default
    except ImportError as exc:
        raise ImportError(
            "gspread and google-auth are required: pip install gspread google-auth"
        ) from exc

    scopes = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive",
    ]

    creds_path = config.google_sheets_credentials_path
    if creds_path and __import__("pathlib").Path(creds_path).exists():
        logger.debug("Authenticating via service account: %s", creds_path)
        creds = Credentials.from_service_account_file(creds_path, scopes=scopes)
    else:
        logger.debug("Service account file not found — using Application Default Credentials")
        creds, _ = google_auth_default(scopes=scopes)

    return gspread.authorize(creds)


def _get_sheet():
    """Return the tracker worksheet, creating the header row if needed."""
    client = _get_client()
    spreadsheet = client.open_by_key(config.google_sheet_id)

    try:
        sheet = spreadsheet.worksheet(config.tracker_sheet_name)
    except Exception:
        sheet = spreadsheet.add_worksheet(
            title=config.tracker_sheet_name, rows=1000, cols=len(COLUMNS)
        )

    # Ensure header row exists
    existing = sheet.row_values(1)
    if existing != COLUMNS:
        sheet.insert_row(COLUMNS, index=1)
        logger.info("Header row written to sheet '%s'", config.tracker_sheet_name)

    return sheet


def _row_to_dict(row: List[str]) -> Dict[str, str]:
    """Zip a sheet row with COLUMNS, padding with empty strings."""
    padded = row + [""] * (len(COLUMNS) - len(row))
    return dict(zip(COLUMNS, padded))


def _dict_to_row(record: Dict[str, Any]) -> List[str]:
    """Serialize a record dict to a sheet row, in COLUMNS order."""
    return [str(record.get(col, "")) for col in COLUMNS]


# ── Public API ────────────────────────────────────────────────────────────────

def append_job(record: Dict[str, Any]) -> str:
    """
    Add a new job record to the sheet.

    Args:
        record: Dict with any subset of COLUMNS keys.

    Returns:
        The job_id (generated if not provided).
    """
    if not record.get("job_id"):
        record["job_id"] = str(uuid.uuid4())[:8]
    if not record.get("status"):
        record["status"] = JobStatus.NEW
    if not record.get("applied_date"):
        record["applied_date"] = ""

    sheet = _get_sheet()
    sheet.append_row(_dict_to_row(record))
    logger.info("Appended job %s — %s @ %s", record["job_id"], record.get("title"), record.get("company"))
    return record["job_id"]


def get_all_jobs() -> List[Dict[str, str]]:
    """Return all job records (excluding the header row)."""
    sheet = _get_sheet()
    rows = sheet.get_all_values()
    if len(rows) <= 1:
        return []
    return [_row_to_dict(row) for row in rows[1:] if any(row)]


def find_job_by_id(job_id: str) -> Optional[Dict[str, str]]:
    """Find a single record by job_id."""
    for record in get_all_jobs():
        if record.get("job_id") == job_id:
            return record
    return None


def update_job(job_id: str, updates: Dict[str, Any]) -> bool:
    """
    Update fields on an existing row by job_id.

    Args:
        job_id: The ID of the row to update.
        updates: Dict of column→value pairs to set.

    Returns:
        True if found and updated, False if job_id not found.
    """
    sheet = _get_sheet()
    rows = sheet.get_all_values()

    for i, row in enumerate(rows):
        if not row:
            continue
        record = _row_to_dict(row)
        if record.get("job_id") == job_id:
            record.update({k: str(v) for k, v in updates.items()})
            sheet_row_index = i + 1  # 1-indexed
            sheet.update(f"A{sheet_row_index}", [_dict_to_row(record)])
            logger.info("Updated job %s: %s", job_id, updates)
            return True

    logger.warning("job_id '%s' not found in sheet", job_id)
    return False


def get_jobs_by_status(status: str) -> List[Dict[str, str]]:
    """Return all jobs with a given status."""
    return [j for j in get_all_jobs() if j.get("status") == status]


def get_stale_applications(after_days: int = 7) -> List[Dict[str, str]]:
    """
    Return APPLIED jobs with no response after `after_days` days.

    Args:
        after_days: Number of days since applied_date with no status change.
    """
    today = date.today()
    stale = []
    for job in get_jobs_by_status(JobStatus.APPLIED):
        applied_str = job.get("applied_date", "")
        if not applied_str:
            continue
        try:
            applied_date = datetime.strptime(applied_str, "%Y-%m-%d").date()
            if (today - applied_date).days >= after_days:
                stale.append(job)
        except ValueError:
            logger.warning("Could not parse applied_date '%s' for job %s", applied_str, job.get("job_id"))
    return stale
