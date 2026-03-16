"""
Job Hunter — Daily Pipeline CLI

Usage:
  python run.py --mode discover          # Find new jobs
  python run.py --mode tailor            # Tailor resumes for NEW jobs
  python run.py --mode score             # ATS score tailored resumes
  python run.py --mode outreach          # Generate LinkedIn msgs + cover letters
  python run.py --mode followup          # Check stale applications
  python run.py --mode all               # Full daily pipeline
  python run.py --mode all --dry-run     # Preview without API calls or sheet writes

Flags:
  --dry-run       Log actions without calling Claude or writing to Sheets
  --mock          Use mock job data (default when Adzuna keys not set)
  --no-enrich     Skip Claude enrichment on job discovery (faster/cheaper)
"""

import argparse
import json
import logging
import sys
from datetime import date
from pathlib import Path

# Configure logging before any local imports
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("run")

# Load .env before config import
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    logger.warning("python-dotenv not installed — using system environment variables only")

from job_hunter.config import REPORTS_DIR, config
from job_hunter.utils.claude_client import get_session_cost
from job_hunter.utils.sheets_client import JobStatus, get_all_jobs, get_jobs_by_status

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _print_header(mode: str) -> None:
    print("\n" + "═" * 60)
    print(f"  JOB HUNTER  |  Mode: {mode.upper()}  |  {date.today()}")
    print("═" * 60 + "\n")


def _print_summary(results: dict) -> None:
    print("\n" + "─" * 60)
    print("  SUMMARY")
    print("─" * 60)
    for key, val in results.items():
        if isinstance(val, list):
            print(f"  {key}: {len(val)}")
        else:
            print(f"  {key}: {val}")
    cost = get_session_cost()
    print(f"\n  Claude usage: {cost['input_tokens']} in / {cost['output_tokens']} out tokens")
    print(f"  Estimated cost: ${cost['estimated_cost_usd']:.4f}")
    print("─" * 60 + "\n")


def _save_report(mode: str, results: dict) -> Path:
    """Save daily run report as JSON."""
    report_path = REPORTS_DIR / f"{date.today()}_{mode}.json"
    report_path.write_text(
        json.dumps({
            "date": date.today().isoformat(),
            "mode": mode,
            "results": {k: v if not isinstance(v, list) else len(v) for k, v in results.items()},
            "claude_cost": get_session_cost(),
        }, indent=2),
        encoding="utf-8",
    )
    logger.info("Report saved: %s", report_path)
    return report_path


# ── Mode handlers ─────────────────────────────────────────────────────────────

def mode_discover(args) -> list:
    from job_hunter.agents import job_discovery
    use_mock = args.mock or not (config.adzuna_app_id and config.adzuna_api_key)
    logger.info("Discovery mode — mock=%s, enrich=%s", use_mock, not args.no_enrich)
    if args.dry_run:
        logger.info("[DRY RUN] Would run job discovery")
        return []
    return job_discovery.run(use_mock=use_mock, enrich=not args.no_enrich)


def mode_tailor(args, jobs: list = None) -> list:
    from job_hunter.agents import resume_tailor
    from job_hunter.utils.sheets_client import get_jobs_by_status

    if jobs is None:
        jobs = get_jobs_by_status(JobStatus.NEW)

    if not jobs:
        logger.info("No NEW jobs to tailor.")
        return []

    logger.info("Tailoring resumes for %d jobs…", len(jobs))
    if args.dry_run:
        logger.info("[DRY RUN] Would tailor %d resumes", len(jobs))
        return jobs

    return resume_tailor.run(jobs)


def mode_score(args, jobs: list = None) -> list:
    from job_hunter.agents import ats_scorer
    from job_hunter.utils.sheets_client import get_jobs_by_status

    if jobs is None:
        jobs = get_jobs_by_status(JobStatus.TAILORING)

    if not jobs:
        logger.info("No TAILORING jobs to score.")
        return []

    logger.info("Scoring %d resumes…", len(jobs))
    if args.dry_run:
        logger.info("[DRY RUN] Would score %d resumes", len(jobs))
        return jobs

    return ats_scorer.run(jobs)


def mode_outreach(args, jobs: list = None) -> list:
    from job_hunter.agents import recruiter_outreach
    from job_hunter.utils.sheets_client import get_jobs_by_status

    if jobs is None:
        jobs = get_jobs_by_status(JobStatus.READY_TO_APPLY)

    if not jobs:
        logger.info("No READY_TO_APPLY jobs for outreach.")
        return []

    logger.info("Generating outreach for %d jobs…", len(jobs))
    if args.dry_run:
        logger.info("[DRY RUN] Would generate outreach for %d jobs", len(jobs))
        return jobs

    return recruiter_outreach.run(jobs)


def mode_followup(args) -> dict:
    from job_hunter.agents import followup_tracker

    logger.info("Running follow-up check…")
    if args.dry_run:
        from job_hunter.utils.sheets_client import get_stale_applications
        stale = get_stale_applications(after_days=config.follow_up_after_days)
        logger.info("[DRY RUN] Would generate follow-ups for %d stale applications", len(stale))
        return {"stale_applications": stale, "followups_generated": 0}

    return followup_tracker.run()


def mode_all(args) -> dict:
    """Run the full daily pipeline end-to-end."""
    logger.info("Running full pipeline…")
    summary = {}

    # Step 1: Discover
    new_jobs = mode_discover(args)
    summary["jobs_discovered"] = len(new_jobs)

    # Step 2: Tailor (freshly discovered jobs go straight through)
    tailored_jobs = mode_tailor(args, jobs=new_jobs) if new_jobs else mode_tailor(args)
    summary["resumes_tailored"] = len(tailored_jobs)

    # Step 3: Score
    scored_jobs = mode_score(args, jobs=tailored_jobs) if tailored_jobs else mode_score(args)
    summary["resumes_scored"] = len(scored_jobs)
    summary["ats_passed"] = len([j for j in scored_jobs if (j.get("ats_score") or 0) >= config.ats_pass_threshold])

    # Step 4: Outreach
    ready_jobs = [j for j in scored_jobs if j.get("ats_score", 0) >= config.ats_pass_threshold]
    outreach_jobs = mode_outreach(args, jobs=ready_jobs) if ready_jobs else mode_outreach(args)
    summary["outreach_generated"] = len(outreach_jobs)

    # Step 5: Follow-up
    followup_result = mode_followup(args)
    summary["followups_generated"] = followup_result.get("followups_generated", 0)

    return summary


# ── CLI entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="AI Job Hunter — daily pipeline for H1B job applications",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        choices=["discover", "tailor", "score", "outreach", "followup", "all"],
        default="all",
        help="Pipeline stage to run (default: all)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview without API calls or sheet writes")
    parser.add_argument("--mock", action="store_true", help="Force mock job data")
    parser.add_argument("--no-enrich", action="store_true", help="Skip Claude enrichment on job discovery")
    args = parser.parse_args()

    _print_header(args.mode)

    if not config.anthropic_api_key and not args.dry_run:
        logger.error("ANTHROPIC_API_KEY not set. Add it to your .env file.")
        sys.exit(1)

    if not config.google_sheet_id and not args.dry_run:
        logger.error("GOOGLE_SHEET_ID not set. Add it to your .env file.")
        sys.exit(1)

    # Dispatch
    mode_map = {
        "discover": lambda: {"jobs_discovered": len(mode_discover(args))},
        "tailor": lambda: {"resumes_tailored": len(mode_tailor(args))},
        "score": lambda: {"resumes_scored": len(mode_score(args))},
        "outreach": lambda: {"outreach_generated": len(mode_outreach(args))},
        "followup": mode_followup,
        "all": mode_all,
    }

    results = mode_map[args.mode](args) if args.mode == "all" else mode_map[args.mode]()
    if not isinstance(results, dict):
        results = {"items_processed": len(results) if isinstance(results, list) else results}

    _print_summary(results)
    _save_report(args.mode, results)


if __name__ == "__main__":
    main()
