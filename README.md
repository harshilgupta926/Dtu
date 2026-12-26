# FounderLink — Tarot Coders

Phase 1 hackathon prototype. Fictional data only; role switching is not authentication. No external keys needed.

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

Includes role previews, searchable discovery, manual pitch draft and download. No real authentication, persistent storage, AI, messaging or admin moderation yet. Do not enter sensitive data. No financial transactions.

## Phase 2

Install dependencies with `python -m pip install -r requirements.txt`. For microphone transcription, install `python -m pip install -r requirements-voice.txt`; first use downloads the multilingual tiny Whisper model. Streamlit microphone input requires browser permission. Set `GEMINI_API_KEY` in the backend process environment to enable Gemini; never commit the key. Optionally set `GEMINI_MODEL` to a model available to your account. Without a key, the app returns an explicitly labeled editable template, not AI output. PDF/PPTX extraction is text-only, up to 50 pages/slides and 10 MB. Matching uses weighted sector, stage, funding and keyword criteria on fictional profiles; no semantic embeddings yet. Run `python -m unittest discover -s tests` before merging. Live provider and browser tests are still required.
