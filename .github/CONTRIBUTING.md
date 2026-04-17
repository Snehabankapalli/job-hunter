# Contributing to Job Hunter

Job Hunter is an AI job search pipeline built on five agents. Contributions are welcome for new agents, improved scoring, better outreach templates, and additional job board integrations.

## Local Setup

```bash
git clone https://github.com/Snehabankapalli/job-hunter.git
cd job-hunter

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

Create a `.env` file in the repo root:

```env
ANTHROPIC_API_KEY=sk-ant-...
GOOGLE_SHEETS_CREDENTIALS_PATH=./secrets/gsheets.json
TRACKER_SHEET_ID=your-sheet-id
```

`ANTHROPIC_API_KEY` is required. Without it, agent calls will fail fast. See `GOOGLE_SHEETS_SETUP.md` for service account setup.

## Base Resume

Agents read a base resume and tailor it per job description. Place your resume at the path referenced in `job_hunter/config.py`, or set `BASE_RESUME_PATH` in `.env`. Accepted formats: `.docx`, `.pdf`, `.md`.

## Running Locally

```bash
python run.py --mode discover --limit 10
python run.py --mode full --job-url "https://example.com/job/123"
```

## Development Workflow

1. Branch from `main`, for example `feat/linkedin-discovery`.
2. Write tests first. The repo targets 90 percent coverage and currently ships 86 tests.
3. Implement the smallest change that makes the tests pass.
4. Run the full test suite locally before pushing.
5. Open a pull request with a short description and a before and after example if agent output changes.

## Testing

```bash
pytest tests/ --cov=job_hunter --cov-report=term-missing -v
```

Targets:

- 86 tests passing minimum
- 90 percent coverage on `job_hunter/`
- No network calls in unit tests, mock the Anthropic client and Google Sheets client

## Code Standards

- `black` for formatting, default line length
- `ruff` for linting, zero warnings
- Type hints on all public agent methods
- Docstrings on every agent class and public method
- No hardcoded API keys, paths, sheet IDs, or prompt strings outside `prompts/`
- Prompts live in `job_hunter/prompts/` and are versioned

## Pull Request Checklist

- [ ] Tests added or updated, all passing
- [ ] Coverage remains at or above 90 percent
- [ ] `black` and `ruff` clean
- [ ] No secrets committed, `.env` stays local
- [ ] README updated for any new CLI flags or env vars
- [ ] Example output included in PR description for agent behavior changes

## Reporting Bugs

Open an issue with:

- Exact command and flags used
- Redacted job description if relevant
- Full stack trace
- Python version and OS
- Whether `ANTHROPIC_API_KEY` and Google Sheets credentials are set

## Security

Do not commit `.env`, service account JSON, resumes, or tracker sheet IDs. Report security issues privately through the maintainer email on the GitHub profile.
