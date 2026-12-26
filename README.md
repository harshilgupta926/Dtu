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
