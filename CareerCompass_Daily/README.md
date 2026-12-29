# CareerCompass AI — Daily Remote AI Job Digest

A personal-use job discovery and email digest. It searches public remote job feeds, filters by region/experience/role, scores relevance against your profile, and can send a Gmail digest. It does not apply to jobs or contact employers.

## Setup (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Configure Gmail locally
Create `.env` only on your computer (never commit it). This project reads environment variables directly; in PowerShell set them for the current terminal:
```powershell
$env:GMAIL_ADDRESS="your_sender@gmail.com"
$env:GMAIL_APP_PASSWORD="your_16_character_google_app_password"
$env:TO_EMAIL="your_recipient@gmail.com"
```
Use a Google App Password with 2-Step Verification, not your normal Gmail password.

## Run
Preview live jobs without sending:
```powershell
python -m jobfinder.main --region india --live-sources
```
Send a real email:
```powershell
python -m jobfinder.main --region india --send
```
Other regions: `gulf`, `asia_pacific`, `europe_uk`. Test offline:
```powershell
python -m jobfinder.main --region india --dry-run
pytest -q
```

## GitHub Actions
Push this folder to a GitHub repository. Under **Settings → Secrets and variables → Actions**, add:
- `GMAIL_ADDRESS`
- `GMAIL_APP_PASSWORD`
- `TO_EMAIL`
- `CC_EMAILS` (optional)

Open **Actions → CareerCompass Daily Job Digests → Run workflow**. First choose `send_email=false` to preview; then run with `send_email=true` after checking the preview. Scheduled weekday runs send automatically at the configured UTC cron times.

## Important limitations
- Public feeds have uneven fields. Some providers expose country restrictions separately or incompletely; the project rejects recognised explicit country-only restrictions, but cannot guarantee every employer's hiring policy is represented in a feed. Review the original vacancy before applying.
- URL validation checks URL format, not whether the vacancy is still open.
- API outages, feed limits and GitHub schedule delays can occur.
- The `state/sent_jobs.json` file is committed by scheduled Actions runs to prevent repeat emails. Do not delete it if you want duplicate prevention to persist.
