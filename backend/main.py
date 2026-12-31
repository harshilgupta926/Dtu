from fastapi import FastAPI

app = FastAPI(title="FounderLink Demo")
PROFILES = [
    {"name":"GreenRoots","role":"Founder","sector":"Agriculture","location":"Jaipur","stage":"Seed","amount":25,"description":"Affordable irrigation for small farms."},
    {"name":"CraftBridge","role":"Founder","sector":"Retail","location":"Kolkata","stage":"Early","amount":15,"description":"Digital marketplace for local artisans."},
    {"name":"Demo Impact Ventures","role":"Investor","sector":"Agriculture","location":"Jaipur","stage":"Seed","amount":30,"description":"Supports sustainable rural businesses."},
    {"name":"Demo Local Capital","role":"Investor","sector":"Retail","location":"Kolkata","stage":"Early","amount":20,"description":"Supports regional commerce."},
]

@app.get("/health")
def health():
    return {"status":"ok","mode":"demo"}

@app.get("/profiles")
def profiles():
    return PROFILES

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field
from backend.intelligence import generate_pitch, rank_investors, transcribe

class PitchInput(BaseModel):
    text: str = Field(min_length=1, max_length=20000)

class MatchInput(PitchInput):
    sector: str = Field(max_length=100)
    stage: str = Field(max_length=100)
    funding: float = Field(ge=0, le=1000000)

@app.post("/pitch/generate")
def pitch_generate(payload: PitchInput):
    try:
        return generate_pitch(payload.text)
    except Exception:
        raise HTTPException(502, "Pitch provider unavailable; check backend configuration.")

@app.post("/match")
def match(payload: MatchInput):
    return rank_investors(PROFILES, payload.text, payload.sector, payload.stage, payload.funding)

@app.post("/transcribe")
async def speech(request: Request, language: str | None = None):
    from starlette.concurrency import run_in_threadpool
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 15 * 1024 * 1024:
            raise HTTPException(413, "Audio exceeds 15 MB.")
    if not data:
        raise HTTPException(400, "Empty audio.")
    try:
        return await run_in_threadpool(transcribe, bytes(data), language)
    except Exception:
        raise HTTPException(503, "Transcription unavailable; check Whisper installation and model download.")

from backend.accounts import router as accounts_router
app.include_router(accounts_router)

from backend.pilot import router as pilot_router
app.include_router(pilot_router)
