"""Central configuration for the job hunter pipeline."""

from dataclasses import dataclass, field
from typing import List
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT_DIR / "output"
REPORTS_DIR = ROOT_DIR / "reports"
DATA_DIR = ROOT_DIR / "job_hunter" / "data"

RESUME_PATH = Path(os.getenv("RESUME_PATH", r"C:\Users\ABC\Documents\Sneha\Fintech\Sneha_Bankapalli_Resume.docx"))
MASTER_RESUME_CACHE = DATA_DIR / "master_resume.json"


@dataclass
class JobCriteria:
    """Search criteria for job discovery."""
    roles: List[str] = field(default_factory=lambda: [
        "Senior Data Engineer",
        "Staff Data Engineer",
        "Lead Data Engineer",
        "Data Engineer",
        "Senior Software Engineer - Data",
        "Data Platform Engineer",
    ])
    locations: List[str] = field(default_factory=lambda: [
        "Seattle, WA",
        "San Francisco, CA",
        "Los Angeles, CA",
        "San Jose, CA",
        "Remote",
        "Remote US",
    ])
    min_salary_usd: int = 120_000
    require_h1b_sponsorship: bool = True
    results_per_run: int = 50


@dataclass
class AppConfig:
    """Top-level application configuration."""
    # Claude
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    claude_model: str = "claude-sonnet-4-6"

    # Google Sheets
    google_sheets_credentials_path: str = field(
        default_factory=lambda: os.getenv(
            "GOOGLE_SHEETS_CREDENTIALS_PATH",
            str(ROOT_DIR / "credentials" / "google_service_account.json"),
        )
    )
    google_sheet_id: str = field(default_factory=lambda: os.getenv("GOOGLE_SHEET_ID", ""))
    tracker_sheet_name: str = "Job Tracker"

    # Adzuna (Phase 2 — leave blank for mock mode)
    adzuna_app_id: str = field(default_factory=lambda: os.getenv("ADZUNA_APP_ID", ""))
    adzuna_api_key: str = field(default_factory=lambda: os.getenv("ADZUNA_API_KEY", ""))

    # Pipeline behaviour
    ats_pass_threshold: int = 80
    follow_up_after_days: int = 7
    max_tailor_retries: int = 1

    # Job criteria
    job_criteria: JobCriteria = field(default_factory=JobCriteria)


# Singleton — import this everywhere
config = AppConfig()
