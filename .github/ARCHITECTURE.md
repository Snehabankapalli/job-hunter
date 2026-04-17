# Job Hunter Architecture

Job Hunter is a five-agent AI pipeline that discovers senior data engineering roles, tailors a resume per job description, scores ATS fit, drafts recruiter outreach, and tracks everything in Google Sheets. The goal is to compress a full day of manual job search into a single command.

## Agents

| Agent | Responsibility | Primary Output |
|---|---|---|
| DiscoveryAgent | Searches job boards for H1B-friendly senior data engineering roles | List of normalized job postings |
| TailorAgent | Customizes the base resume for a given job description | Tailored resume text or docx |
| ATSAgent | Scores tailored resume against the job description | Score 0 to 100 plus keyword gap report |
| OutreachAgent | Drafts a recruiter or hiring manager email | Subject line plus email body |
| TrackerAgent | Appends or updates a row in the Google Sheet tracker | Sheet row with status, score, links |

## Orchestration Flow

```mermaid
flowchart LR
    S[Start run.py] --> D[DiscoveryAgent]
    D -->|job postings| T[TailorAgent]
    T -->|tailored resume| A[ATSAgent]
    A -->|score plus gaps| O[OutreachAgent]
    O -->|email draft| R[TrackerAgent]
    R -->|row appended| E[End]
```

## Per-Agent Responsibilities

```mermaid
flowchart TB
    subgraph Discovery
        D1[Query job boards]
        D2[Filter H1B-friendly]
        D3[Filter senior DE level]
        D4[Deduplicate by company plus title]
    end
    subgraph Tailor
        T1[Load base resume]
        T2[Extract JD keywords]
        T3[Claude rewrite bullets]
        T4[Preserve dates and employers]
    end
    subgraph ATS
        A1[Keyword match score]
        A2[Section completeness check]
        A3[Readability check]
        A4[Gap report]
    end
    subgraph Outreach
        O1[Identify recruiter angle]
        O2[Draft subject line]
        O3[Draft 120-word email]
        O4[Suggest follow-up cadence]
    end
    subgraph Tracker
        R1[Open Google Sheet]
        R2[Append or update row]
        R3[Log score, link, status]
        R4[Schedule follow-up date]
    end
```

## Data Flow

```mermaid
flowchart LR
    BR[Base resume .docx] --> T
    JD[Job description] --> T
    JD --> A
    T[TailorAgent] -->|tailored resume| A[ATSAgent]
    A -->|score, gaps| O[OutreachAgent]
    JD --> O
    O -->|subject, body| R[TrackerAgent]
    T --> R
    A --> R
    R --> GS[(Google Sheet)]
```

## Integrations

```mermaid
flowchart LR
    JH[Job Hunter] -->|HTTPS| JB[Job boards]
    JH -->|Anthropic SDK| CL[Claude Sonnet 4.6]
    JH -->|gspread| GS[Google Sheets API]
    JH -->|optional| GM[Gmail drafts]
```

- Job boards: LinkedIn, Indeed, company career pages accessed through structured adapters under `job_hunter/sources/`.
- Anthropic Claude API: `claude-sonnet-4-6` is the default model for tailoring, scoring, and drafting.
- Google Sheets: write access through a service account JSON credential.
- Gmail drafts: optional, enabled when OAuth is configured.

## Tech Stack

| Layer | Choice |
|---|---|
| Runtime | Python 3.11 |
| LLM | Anthropic Claude, model `claude-sonnet-4-6` |
| SDK | `anthropic` Python SDK |
| Sheets | `gspread` with service account auth |
| Docx | `python-docx` for resume read and write |
| Testing | `pytest`, `pytest-cov`, 86 tests, 90 percent coverage target |
| Config | `.env` loaded via `python-dotenv` |

## Repository Layout

```
job-hunter/
  job_hunter/
    agents/
      discovery.py
      tailor.py
      ats.py
      outreach.py
      tracker.py
    prompts/           # Versioned prompt strings
    sources/           # Job board adapters
    config.py
  tests/               # 86 tests
  run.py               # CLI entry point
  requirements.txt
  GOOGLE_SHEETS_SETUP.md
```

## Failure Handling

- Each agent validates its input before making any API call.
- LLM calls are retried with exponential backoff on transient errors.
- If one job in a batch fails, the pipeline logs and continues with the next.
- Tracker writes are idempotent, keyed by job URL plus run date.

## Extension Points

- Add a new job board by implementing a `Source` adapter with `search(query) -> List[JobPosting]`.
- Add a new scoring dimension by extending `ATSAgent` with an additional sub-score.
- Swap the model by setting `CLAUDE_MODEL` in `.env`.
