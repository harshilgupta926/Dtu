"""Authenticated pilot features; Supabase RLS remains the authorization boundary."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from backend.accounts import identity, member, own_profile, table, ensure_admin
from backend.intelligence import generate_pitch, local_pitch_template, transcribe

router = APIRouter(prefix="/account", tags=["Pilot"])


class LivePitch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=20000)
    use_ai: bool = False


@router.post("/pitch/generate")
def pitch(data: LivePitch, user=Depends(identity)):
    member(user)
    profile = own_profile(user)
    if not profile or profile["role"] != "Founder":
        raise HTTPException(403, "Founder account required.")
    try:
        return generate_pitch(data.text) if data.use_ai else local_pitch_template(data.text)
    except Exception:
        raise HTTPException(502, "Pitch generation unavailable. Try the local template instead.") from None


@router.post("/pitch/transcribe")
async def speech(request: Request, language: str | None = None, user=Depends(identity)):
    from starlette.concurrency import run_in_threadpool
    member(user)
    profile = await run_in_threadpool(own_profile, user)
    if not profile or profile["role"] != "Founder":
        raise HTTPException(403, "Founder account required.")
    if language not in (None, "hi", "en", "bn", "ta", "te", "mr", "gu", "kn", "ml", "pa"):
        raise HTTPException(400, "Unsupported language.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 15 * 1024 * 1024:
            raise HTTPException(413, "Audio exceeds 15 MB.")
        data.extend(chunk)
    if not data:
        raise HTTPException(400, "Empty audio.")
    try:
        return await run_in_threadpool(transcribe, bytes(data), language)
    except Exception:
        raise HTTPException(503, "Transcription unavailable. Check Whisper installation and model availability.") from None


class Share(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    brief: str = Field(min_length=1, max_length=5000)


@router.get("/pitch-shares")
def shares(user=Depends(identity)):
    member(user)
    return table("GET", "fl_pitch_shares", user, params={"select":"connection_id,brief,created_at"})


@router.post("/pitch-shares/{connection_id}")
def share(connection_id: UUID, data: Share, user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_connections", user, params={"id":"eq."+str(connection_id)})
    if not rows or rows[0]["founder_id"] != user["id"] or rows[0]["status"] != "accepted":
        raise HTTPException(403, "Only the founder in an accepted connection can share a pitch.")
    table("POST", "fl_pitch_shares", user,
          json={"connection_id":str(connection_id), "brief":data.brief},
          headers={"Prefer":"return=minimal"})
    return {"ok":True}


@router.delete("/pitch-shares/{connection_id}")
def unshare(connection_id: UUID, user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_connections", user, params={"id":"eq."+str(connection_id)})
    if not rows or rows[0]["founder_id"] != user["id"]:
        raise HTTPException(403, "Only the founder may withdraw their pitch.")
    table("DELETE", "fl_pitch_shares", user, params={"connection_id":"eq."+str(connection_id)})
    return {"ok":True}


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: Literal["Spam", "Misleading profile", "Harassment", "Other"]
    details: str = Field(min_length=1, max_length=1000)


@router.post("/reports/{target}")
def report(target: UUID, data: Report, user=Depends(identity)):
    member(user)
    if str(target) == user["id"] or not own_profile(user):
        raise HTTPException(403, "A member profile and a different target are required.")
    table("POST", "fl_reports", user,
          json={"reporter_id":user["id"], "target_id":str(target), **data.model_dump()},
          headers={"Prefer":"return=minimal"})
    return {"ok":True}


@router.get("/reports")
def reports(user=Depends(identity)):
    return table("GET", "fl_reports", user, params={"order":"created_at.desc"})


class Resolution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["resolved", "dismissed"]


@router.patch("/reports/{report_id}")
def resolve(report_id: UUID, data: Resolution, user=Depends(identity)):
    ensure_admin(user)
    rows = table("PATCH", "fl_reports", user, params={"id":"eq."+str(report_id),"status":"eq.pending"},
                 json={"status":data.status}, headers={"Prefer":"return=representation"})
    if not rows:
        raise HTTPException(409, "Report is no longer pending.")
    return rows[0]


@router.post("/reports/{report_id}/hide-profile")
def hide_profile(report_id: UUID, user=Depends(identity)):
    ensure_admin(user)
    rows = table("GET", "fl_reports", user, params={"id":"eq."+str(report_id),"status":"eq.pending"})
    if not rows:
        raise HTTPException(404, "Pending report not found.")
    updated = table("PATCH", "fl_profiles", user,
        params={"id":"eq."+rows[0]["target_id"],"status":"eq.approved"},
        json={"status":"rejected"}, headers={"Prefer":"return=representation"})
    if not updated:
        raise HTTPException(409, "Profile is not currently approved.")
    return {"ok":True}


@router.get("/admin/analytics")
def admin_analytics(user=Depends(identity)):
    ensure_admin(user)
    profiles = table("GET", "fl_profiles", user, params={"select": "role,status"})
    reports_rows = table("GET", "fl_reports", user, params={"select": "status"})
    return {
        "profiles_total": len(profiles),
        "founders": sum(p["role"] == "Founder" for p in profiles),
        "investors": sum(p["role"] == "Investor" for p in profiles),
        "approved_profiles": sum(p["status"] == "approved" for p in profiles),
        "pending_profiles": sum(p["status"] == "pending" for p in profiles),
        "rejected_profiles": sum(p["status"] == "rejected" for p in profiles),
        "reports_total": len(reports_rows),
        "pending_reports": sum(r["status"] == "pending" for r in reports_rows),
    }
