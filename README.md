# AI Job Hunter Pipeline

[![CI](https://github.com/Snehabankapalli/job-hunter/actions/workflows/ci.yml/badge.svg)](https://github.com/Snehabankapalli/job-hunter/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An agentic job-search automation system built with Claude AI. Discovers H1B-friendly senior data engineering roles, tailors your resume per JD, scores ATS compatibility, generates recruiter outreach, and tracks follow-ups, all from a single CLI command.

```
python run.py --mode all
```

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         run.py  (CLI Orchestrator)                   │
└──────────┬──────────────┬──────────────┬──────────────┬─────────────┘
           │              │              │              │
           ▼              ▼              ▼              ▼
   ┌───────────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐
   │ Job Discovery │ │ Resume   │ │   ATS    │ │    Recruiter     │
   │    Agent      │ │ Tailor   │ │  Scorer  │ │    Outreach      │
   │               │ │  Agent   │ │  Agent   │ │     Agent        │
   │ Adzuna API    │ │          │ │          │ │                  │
   │ + H1B scorer  │ │ Claude   │ │ 0–100    │ │ LinkedIn msgs    │
   │ + Claude      │ │ keyword  │ │ score    │ │ Cover letters    │
   │   enrichment  │ │ inject   │ │ + retry  │ │                  │
   └───────┬───────┘ └────┬─────┘ └────┬─────┘ └────────┬─────────┘
           │              │            │                  │
           └──────────────┴────────────┴──────────────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │   Follow-up Tracker Agent   │
                    │  Stale app detection         │
                    │  Email + LinkedIn follow-ups │
                    └─────────────────────────────┘
                                  │
                    ┌─────────────▼──────────────┐
                    │    Google Sheets Tracker    │
                    │  NEW → TAILORING → SCORED   │
                    │  → READY_TO_APPLY → APPLIED │
                    │  → FOLLOW_UP_SENT           │
                    └─────────────────────────────┘
```

---

## Pipeline Stages

| Stage | Command | What It Does |
|---|---|---|
| **Discover** | `--mode discover` | Fetches jobs from Adzuna API (or mock), filters H1B-friendly roles, scores relevance with Claude |
| **Tailor** | `--mode tailor` | Extracts JD keywords via Claude, injects them into your `.docx` resume |
| **Score** | `--mode score` | ATS-scores tailored resume vs. JD (0–100), auto-retries below threshold |
| **Outreach** | `--mode outreach` | Generates LinkedIn recruiter messages + tailored cover letters |
| **Follow-up** | `--mode followup` | Detects stale applications (7+ days), generates follow-up email + LinkedIn message |
| **All** | `--mode all` | Runs full pipeline end-to-end |

---

## Setup

### 1. Clone & Install

```bash
git clone https://github.com/Snehabankapalli/job-hunter
cd job-hunter
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
ANTHROPIC_API_KEY=sk-ant-...
GOOGLE_SHEET_ID=<your-sheet-id>
GOOGLE_SHEETS_CREDENTIALS_PATH=credentials/google_service_account.json
RESUME_PATH=/path/to/Your_Resume.docx

# Optional — leave blank to use mock jobs
ADZUNA_APP_ID=
ADZUNA_API_KEY=
```

### 3. Google Sheets Setup

See [GOOGLE_SHEETS_SETUP.md](GOOGLE_SHEETS_SETUP.md) for step-by-step instructions to create the service account and tracker sheet.

### 4. Run

```bash
# Full daily pipeline
python run.py --mode all

# Preview without API calls
python run.py --mode all --dry-run

# Force mock jobs (no Adzuna keys needed)
python run.py --mode all --mock

# Individual stages
python run.py --mode discover
python run.py --mode tailor
python run.py --mode score
python run.py --mode outreach
python run.py --mode followup
```

---

## Output Files

```
output/
├── resumes/          # Tailored .docx resumes — one per job
├── outreach/         # LinkedIn messages + cover letters (.txt)
└── followups/        # Follow-up emails + LinkedIn messages (.txt)

reports/
└── YYYY-MM-DD_all.json   # Daily run summary with Claude token cost
```

---

## Configuration

Key settings in `job_hunter/config/settings.py` or via environment:

| Setting | Default | Description |
|---|---|---|
| `ats_pass_threshold` | `80` | Minimum ATS score to proceed to outreach |
| `follow_up_after_days` | `7` | Days before auto-generating follow-up |
| `max_tailor_retries` | `1` | Resume tailor retries if ATS score fails |
| `claude_model` | `claude-sonnet-4-6` | Claude model for all agents |
| `results_per_run` | `50` | Max jobs to fetch per discovery run |

Job search criteria (roles, locations, salary floor) are in `JobCriteria` in the same file.

---

## Tech Stack

- **AI:** Claude Sonnet (`anthropic` SDK) — all enrichment, tailoring, scoring, and copy generation
- **Job Data:** Adzuna Jobs API (free tier) + mock fallback
- **Resume:** `python-docx` — reads and writes `.docx` in place
- **Tracker:** Google Sheets via `gspread`
- **CLI:** `argparse` — single entry point with `--mode` flag

---

## Tests

```bash
# Run all tests
pytest tests/

# With coverage
pytest tests/ --cov=job_hunter --cov-report=term-missing
```

**86 tests | 90% coverage**

---

## Status Flow

```
NEW → TAILORING → SCORED → READY_TO_APPLY → APPLIED → FOLLOW_UP_SENT
                                                  ↑
                                          (manual — you click Apply)
```

The pipeline automates everything up to READY_TO_APPLY. Actual submission is manual — by design.

---

## Notes on H1B

The discovery agent filters for companies with documented H1B sponsorship history. Outreach messages and cover letters mention the sponsorship requirement naturally — no hiding it, no surprises.

---

Built with Claude Code.
