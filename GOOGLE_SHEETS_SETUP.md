# Google Sheets Setup (One-time, ~10 minutes)

## Step 1 — Create a Google Cloud Project
1. Go to https://console.cloud.google.com/
2. Create a new project: `job-hunter`
3. Enable these two APIs:
   - **Google Sheets API**
   - **Google Drive API**

## Step 2 — Create a Service Account
1. IAM & Admin → Service Accounts → Create Service Account
2. Name: `job-hunter-bot`
3. Skip role assignment → Done
4. Click the service account → Keys tab → Add Key → JSON
5. Download the JSON file
6. Save it to: `credentials/google_service_account.json` in this project

## Step 3 — Create the Tracking Sheet
1. Go to https://sheets.google.com and create a new spreadsheet
2. Name it: `Job Applications — Sneha`
3. Copy the sheet ID from the URL:
   `https://docs.google.com/spreadsheets/d/**SHEET_ID**/edit`
4. Add this to your `.env`:
   ```
   GOOGLE_SHEET_ID=<paste SHEET_ID here>
   ```

## Step 4 — Share Sheet with Service Account
1. In your spreadsheet → Share
2. Add the service account email (from the JSON file, field: `client_email`)
3. Give it **Editor** access

## Step 5 — Test the Connection
```bash
python -c "from job_hunter.utils.sheets_client import get_all_jobs; print(get_all_jobs())"
```

Expected output: `[]` (empty list — no jobs yet)

---

The pipeline will auto-create the header row on first run.
