# FounderLink — Tarot Coders

Hackathon prototype with a fictional demo and optional authenticated Supabase account workspace. No external keys are needed for demo mode.

## Windows CMD setup (Python 3.11 or 3.12)

```cmd
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn backend.main:app --port 8000
```

Open a second CMD in the same repository:

```cmd
.venv\Scripts\python -m streamlit run frontend/app.py
```

Open http://localhost:8501. API docs: http://localhost:8000/docs.

Tests: `.venv\Scripts\python -m unittest discover -s tests`.

Demo includes role previews, searchable discovery, manual pitch draft and download. Do not enter sensitive data in the demo. No financial transactions.

## Phase 2

Install dependencies with `python -m pip install -r requirements.txt`. For microphone transcription, install `python -m pip install -r requirements-voice.txt`; first use downloads the multilingual tiny Whisper model. Streamlit microphone input requires browser permission. Set `GEMINI_API_KEY` in the backend process environment to enable Gemini; never commit the key. Optionally set `GEMINI_MODEL` to a model available to your account. Without a key, the app returns an explicitly labeled editable template, not AI output. PDF/PPTX extraction is text-only, up to 50 pages/slides and 10 MB. Matching uses weighted sector, stage, funding and keyword criteria on fictional profiles; no semantic embeddings yet. Run `python -m unittest discover -s tests` before merging. Live provider and browser tests are still required.

## Phase 3 — account workspace

The fictional demo remains available without external credentials. Click **Open account workspace** in the sidebar to use real accounts. The live and demo sessions are intentionally separate; switching clears unsaved data.

The backend needs the Supabase project URL and a **publishable** key (starts with `sb_publishable_`). Do not use a service-role or secret key. In Windows CMD, before launching the backend:

```cmd
set "SUPABASE_URL=https://YOUR-PROJECT.supabase.co"
set "SUPABASE_PUBLISHABLE_KEY=YOUR-PUBLISHABLE-KEY"
.venv\Scripts\python -m uvicorn backend.main:app --port 8000
```

For a new project, run `database/phase3.sql` once in the Supabase SQL editor or as a migration. The FounderLink project created for this implementation already has the schema applied. Keep email confirmation enabled, anonymous sign-ins disabled, and configure the authentication Site URL/allowed redirect URLs for the actual app. On a local email confirmation flow, return to the account workspace and sign in after confirming. Production hosting must use HTTPS for the frontend/backend and appropriate email sending configuration.

Users register with email/password, confirm email, create an immutable Founder or Investor role, and submit public-safe profile information for approval. All edited profiles return to pending review. Reviewed profiles are discoverable by other signed-in members. Approval is review of submitted profile content, not identity verification or financial certification. Private pitch drafts and shortlists are per-account; drafts are saved explicitly. Matching uses the approved directory and the founder's profile criteria.

### Reviewer setup

Create and confirm a separate reviewer account first. A trusted database administrator can enable the reviewer role in the SQL editor (replace the email with the actual confirmed reviewer email):

```sql
update auth.users
set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"founderlink_admin":true}'::jsonb
where email = 'reviewer@example.com' and email_confirmed_at is not null;
```

Sign out and sign in again to refresh the claims. Never make reviewer status user-editable. The reviewer can only review submitted profile rows through the account UI. Both API authorization and RLS enforce the restrictions.

No real signup email was sent during automated testing. End-to-end email confirmation, reviewer sign-in, and live two-account testing still require user-controlled confirmed email accounts. Google sign-in requires Google OAuth client configuration and is deferred; voice, document import and optional Gemini are currently in demo Pitch Studio, with a private editable template in the live workspace. No payment functionality, formal KYC, or production-readiness claim.

## Phase 4 — matching and secure connections

Apply `database/phase4.sql` and then `database/phase4_contact_binding.sql` once after Phase 3; this adds an investor minimum ticket, private contact preferences and persistent connection records. On the existing FounderLink project both migrations are applied. Run `database/test_phase4.sql` for rollback-only database checks. No service-role key is needed.

Both roles see the same explainable score for a pair: exact industry 40, same stage 35 (adjacent stage 17.5), same city 25 (investor location Remote, Anywhere or Remote-friendly gets 12.5). Unmatched criteria earn zero. Funding compatibility checks the founder's ask against the investor's inclusive minimum and maximum ticket, and ranks compatible profiles first. These are discovery criteria, not a funding probability or investment recommendation. No semantic vector search is implemented.

In **Connections**, opt in to share your confirmed sign-in email with accepted connections. Approved founders and investors can send a request from Discovery. Only the recipient can accept or decline; the sender can withdraw. Either can revoke an accepted connection. Contact data is private until acceptance and both profiles stay approved. Disabling contact sharing removes future access to your email; previous recipients may retain it. Closed pairs cannot be reopened in this pilot. Requests and status changes appear when refreshing or navigating; push notifications and WebSockets are deferred. The fictional demo remains independent. For a presentation, open **Handshake Demo**, send a request as a Founder, switch to Investor, accept it and demonstrate contact unlock/revocation. No live accounts or real contacts are used.

### Free registration password safety check

New registrations through FounderLink FastAPI are checked with the free Have I Been Pwned Pwned Passwords range API. Only the first five hexadecimal characters of a SHA-1 lookup hash are sent over HTTPS, with response padding requested. Full passwords, full hashes and email addresses are not sent to that service. Known exposed passwords are rejected. If the provider is unavailable, registration fails closed with a retry message; existing sign-in is unchanged. The backend needs outbound HTTPS access to api.pwnedpasswords.com.

This is an application-level check, **not** Supabase's native leaked-password protection. Direct calls to Supabase Auth bypass it, so the Supabase advisor warning remains until native protection is enabled on an eligible paid plan. No billing or authentication configuration was changed. Automated tests mock the external range service.

## Phase 5 — Complete platform features

Apply `database/phase5.sql` once after `phase3.sql`, `phase4.sql`, and `phase4_contact_binding.sql`. It adds `fl_shared_pitches` and `fl_reports` with strict RLS policies and deletes no existing data.

### Environment variables (Windows CMD)

```cmd
set "SUPABASE_URL=https://YOUR-PROJECT.supabase.co"
set "SUPABASE_PUBLISHABLE_KEY=YOUR-PUBLISHABLE-KEY"
set "GEMINI_API_KEY=YOUR-GEMINI-KEY"
set "GEMINI_MODEL=gemini-2.5-flash"
set "WHISPER_MODEL=tiny"
```

### What is verified vs. requires external configuration

| Feature | Status |
|---|---|
| Two-sided matching with funding gap calculation & filters | Verified via unit tests |
| Pitch Studio template fallback & missing-detail follow-up questions | Verified via unit tests |
| Password recovery & resend confirmation endpoints | Verified via mocked unit tests (live email requires Supabase SMTP) |
| Google OAuth authorize URL generation | Verified via unit tests (requires Google OAuth client in Supabase Dashboard) |
| Gemini structured pitch generation | Requires `GEMINI_API_KEY` |
| Whisper multilingual voice transcription | Requires `requirements-voice.txt` (`faster-whisper`) and model download |
| Shared pitches, abuse reporting & admin moderation/analytics | Backend & RLS migration verified via unit tests; apply `database/phase5.sql` in Supabase |
| Streamlit UI tests (`test_live_ui`, `test_workspace`) | Require `pip install -r requirements.txt` |

### Free-tier deployment

- **Backend**: Deploy FastAPI (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`) on Render / Railway / Fly.io free tier with the environment variables above.
- **Frontend**: Deploy Streamlit (`streamlit run frontend/app.py`) on Streamlit Community Cloud pointing to the deployed backend URL.
- **Database & Auth**: Existing Supabase free-tier project with `phase3.sql`, `phase4.sql`, `phase4_contact_binding.sql`, and `phase5.sql` applied.

