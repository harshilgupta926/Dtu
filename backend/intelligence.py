"""Local transcription, optional Gemini pitch streamlining, and explainable demo matching."""
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path

import requests

STREAMLINE_PROMPT = """
You are an expert venture capital analyst and startup pitch coach. Your objective is to take unstructured, rambling inputs from founders seeking investors (or investors seeking opportunities) and transform them into a clean, concise, investment-ready pitch.

### Rules & Behavior:
1. NO FLUFF, NO COMMENTARY: Do not include conversational filler. Output only the structured categories.
2. MISSING DATA HANDLING: If critical details are missing, list them first as targeted questions.
3. OUTPUT FORMAT: Organize the response strictly into:
- [MISSING DATA]
- [INDUSTRY / SECTOR]
- [STAGE]
- [THE ASK]
- [CORE OBJECTIVE / VALUE PROP]
- [CLEANED PITCH]
""".strip()


@lru_cache(maxsize=1)
def whisper_model():
    from faster_whisper import WhisperModel
    return WhisperModel(os.getenv("WHISPER_MODEL", "base"), device="cpu", compute_type="int8")


def transcribe(data, language=None):
    """Transcribe audio bytes to text using local faster-whisper."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "recording.wav"
        path.write_bytes(data)
        segments, info = whisper_model().transcribe(str(path), language=language, beam_size=3)
        return {"text": " ".join(s.text.strip() for s in segments), "language": info.language}


def follow_up_questions(text):
    """Identify missing business details without fabricating facts."""
    lower = text.casefold()
    checks = [
        (["problem", "pain", "challenge", "issue", "struggle"], "What specific problem are your customers facing today?"),
        (["customer", "user", "market", "audience", "segment", "buyer"], "Who is your primary target customer or market segment?"),
        (["revenue", "price", "pricing", "charge", "subscription", "margin", "model"], "How does your business make money (pricing or revenue model)?"),
        (["traction", "pilot", "paying", "waitlist", "growth", "users"], "What real evidence or traction do you have so far (or state clearly if pre-launch)?"),
        (["funding", "raise", "lakh", "crore", "usd", "capital", "ask", "ticket"], "How much funding are you raising, and is it equity, grant, or debt?"),
        (["use of funds", "spend", "allocation", "runway", "hiring", "milestone"], "How will you use the funds over the next 6–12 months?"),
    ]
    return [question for keywords, question in checks if not any(k in lower for k in keywords)]


def local_pitch_template(text):
    return {
        "mode": "local template",
        "pitch": f"Business concept:\n{text}\n\nProblem: [confirm]\nSolution: [confirm]\nTarget market: [confirm]\nBusiness model: [confirm]\nEvidence / traction: [confirm]\nFunding ask: [confirm amount and currency]\nUse of funds: [confirm]\nNext steps: [confirm]",
        "follow_up_questions": follow_up_questions(text),
    }


def generate_pitch(text):
    """Streamline raw founder/investor input into a structured pitch."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return local_pitch_template(text)
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key},
        json={
            "systemInstruction": {"parts": [{"text": STREAMLINE_PROMPT}]},
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 800},
        },
        timeout=45,
    )
    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    return {
        "mode": "Gemini",
        "pitch": "\n".join(p["text"] for p in parts if "text" in p).strip(),
        "follow_up_questions": follow_up_questions(text),
    }


def tokens(text):
    return set(re.findall(r"\w+", text.casefold()))


def rank_investors(profiles, text, sector, stage, funding):
    result = []
    for p in profiles:
        if p["role"] != "Investor":
            continue
        score = 0
        reasons = []
        if p["sector"].casefold() == sector.casefold():
            score += 45
            reasons.append("Sector alignment (+45)")
        if p["stage"].casefold() == stage.casefold():
            score += 20
            reasons.append("Stage alignment (+20)")
        if 0 < funding <= p["amount"]:
            score += 25
            reasons.append("Ask within demo funding amount (+25)")
        overlap = tokens(text) & tokens(p["description"] + " " + p["sector"])
        overlap -= {"a", "an", "the", "for", "and", "to", "in", "of", "is"}
        points = min(10, len(overlap) * 2)
        if points:
            score += points
            reasons.append(f"Keyword overlap (+{points})")
        result.append({"profile": p, "score": score, "reasons": reasons or ["No matching criteria"]})
    return sorted(result, key=lambda x: (-x["score"], x["profile"]["name"]))
