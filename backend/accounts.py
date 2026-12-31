"""Live workspace. Supabase verifies tokens and enforces database RLS."""
import os
from typing import Literal
from uuid import UUID

import requests
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from backend.matching import rank_matches
from backend.password_security import is_exposed, PasswordCheckUnavailable

router = APIRouter(prefix="/account", tags=["Accounts"])


def settings():
    return os.getenv("SUPABASE_URL", "").rstrip("/"), os.getenv("SUPABASE_PUBLISHABLE_KEY", "")


def call(method, path, token=None, **kwargs):
    url, key = settings()
    if not url.startswith("https://") or not key.startswith("sb_publishable_"):
        raise HTTPException(503, "Live workspace has not been configured.")
    headers = {"apikey": key, "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    headers.update(kwargs.pop("headers", {}))
    try:
        response = requests.request(method, url + path, headers=headers, timeout=15, **kwargs)
    except requests.RequestException:
        raise HTTPException(503, "Account service unavailable.")
    if not response.ok:
        if response.status_code in (401, 403):
            raise HTTPException(response.status_code, "Access denied or session expired.")
        if response.status_code == 429:
            raise HTTPException(429, "Too many attempts. Try again later.")
        raise HTTPException(400 if response.status_code < 500 else 502, "Account service rejected the request.")
    return response.json() if response.content else None


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class Refresh(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


def session_result(result):
    return {k: result[k] for k in ("access_token", "refresh_token", "expires_in") if result.get(k)}


@router.get("/config")
def config():
    url, key = settings()
    return {"enabled": url.startswith("https://") and key.startswith("sb_publishable_")}


@router.post("/signup")
def signup(data: Credentials):
    if not config()["enabled"]:
        raise HTTPException(503, "Live workspace has not been configured.")
    try:
        exposed = is_exposed(data.password)
    except PasswordCheckUnavailable:
        raise HTTPException(503, "Password safety check temporarily unavailable. Try registering again later.") from None
    if exposed:
        raise HTTPException(400, "This password appears in known data breaches. Choose a different, unique password.")
    result = call("POST", "/auth/v1/signup", json=data.model_dump())
    return session_result(result)


@router.post("/login")
def login(data: Credentials):
    return session_result(call("POST", "/auth/v1/token?grant_type=password", json=data.model_dump()))


@router.post("/refresh")
def refresh(data: Refresh):
    return session_result(call("POST", "/auth/v1/token?grant_type=refresh_token", json=data.model_dump()))


class EmailOnly(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=254)


@router.post("/recover")
def recover_password(data: EmailOnly):
    if not config()["enabled"]:
        raise HTTPException(503, "Live workspace has not been configured.")
    call("POST", "/auth/v1/recover", json={"email": data.email})
    return {"ok": True, "message": "If an account exists for that email, a password reset link has been sent."}


@router.post("/resend")
def resend_confirmation(data: EmailOnly):
    if not config()["enabled"]:
        raise HTTPException(503, "Live workspace has not been configured.")
    call("POST", "/auth/v1/resend", json={"type": "signup", "email": data.email})
    return {"ok": True, "message": "If the email is awaiting confirmation, a new link has been sent."}


@router.get("/oauth/google")
def oauth_google(redirect_to: str = ""):
    url, _ = settings()
    if not config()["enabled"]:
        raise HTTPException(503, "Live workspace has not been configured.")
    from urllib.parse import urlencode
    params = {"provider": "google"}
    if redirect_to and (redirect_to.startswith("http://localhost") or redirect_to.startswith("https://")):
        params["redirect_to"] = redirect_to
    return {"provider": "google", "url": f"{url}/auth/v1/authorize?{urlencode(params)}"}


def identity(authorization: str = Header(default="")):
    if not authorization.startswith("Bearer ") or not authorization[7:]:
        raise HTTPException(401, "Sign in required.")
    token = authorization[7:]
    user = call("GET", "/auth/v1/user", token)
    if not user.get("email_confirmed_at") or user.get("is_anonymous"):
        raise HTTPException(403, "Confirm your email first.")
    return {"token": token, "id": str(UUID(user["id"])),
            "email": user.get("email", ""),
            "admin": user.get("app_metadata", {}).get("founderlink_admin") is True}


@router.post("/logout")
def logout(user=Depends(identity)):
    call("POST", "/auth/v1/logout?scope=local", user["token"])
    return {"ok": True}


def table(method, name, user, **kwargs):
    return call(method, "/rest/v1/" + name, user["token"], **kwargs)


def own_profile(user):
    rows = table("GET", "fl_profiles", user, params={"id": "eq." + user["id"]})
    return rows[0] if rows else None


@router.get("/me")
def me(user=Depends(identity)):
    return {"id": user["id"], "email": user["email"], "admin": user["admin"],
            "profile": own_profile(user)}


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    role: Literal["Founder", "Investor"]
    name: str = Field(min_length=1, max_length=120)
    sector: str = Field(min_length=1, max_length=100)
    location: str = Field(min_length=1, max_length=120)
    stage: Literal["Seed", "Early", "Growth"]
    amount: float = Field(gt=0, le=1000000)
    description: str = Field(min_length=1, max_length=2000)
    minimum_amount: float = Field(default=0, ge=0, le=1000000)

    @model_validator(mode="after")
    def ticket_range(self):
        if self.minimum_amount > self.amount or (self.role == "Founder" and self.minimum_amount != 0):
            raise ValueError("Invalid investor ticket range")
        return self


@router.put("/profile")
def profile(data: Profile, user=Depends(identity)):
    if user["admin"]:
        raise HTTPException(403, "Reviewer accounts do not edit profiles.")
    current = own_profile(user)
    values = data.model_dump()
    if current:
        if current["role"] != values.pop("role"):
            raise HTTPException(400, "Account role cannot be changed.")
        table("PATCH", "fl_profiles", user, params={"id": "eq." + user["id"]}, json=values,
              headers={"Prefer": "return=minimal"})
    else:
        table("POST", "fl_profiles", user, json={**values, "id": user["id"]}, headers={"Prefer": "return=minimal"})
    return own_profile(user)


@router.get("/directory")
def directory(user=Depends(identity)):
    return table("GET", "fl_profiles", user, params={"status": "eq.approved", "id": "neq." + user["id"], "order": "name"})


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str = Field(max_length=20000)
    draft: str = Field(min_length=1, max_length=30000)

    @field_validator("draft")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Draft cannot be empty")
        return value


@router.get("/draft")
def draft(user=Depends(identity)):
    rows = table("GET", "fl_pitches", user, params={"user_id": "eq." + user["id"]})
    return rows[0] if rows else None


@router.put("/draft")
def save_draft(data: Draft, user=Depends(identity)):
    p = own_profile(user)
    if not p or p["role"] != "Founder":
        raise HTTPException(403, "Founder account required.")
    from datetime import datetime, timezone
    table("POST", "fl_pitches", user,
          json={**data.model_dump(), "user_id": user["id"], "updated_at": datetime.now(timezone.utc).isoformat()},
          headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    return {"ok": True}


@router.get("/shortlist")
def shortlist(user=Depends(identity)):
    return table("GET", "fl_shortlists", user, params={"user_id": "eq." + user["id"]})


@router.put("/shortlist/{target}")
def add_shortlist(target: UUID, user=Depends(identity)):
    table("POST", "fl_shortlists", user, json={"user_id": user["id"], "target_id": str(target)},
          headers={"Prefer": "resolution=ignore-duplicates,return=minimal"})
    return {"ok": True}


@router.delete("/shortlist/{target}")
def remove_shortlist(target: UUID, user=Depends(identity)):
    table("DELETE", "fl_shortlists", user, params={"user_id": "eq." + user["id"], "target_id": "eq." + str(target)})
    return {"ok": True}


@router.get("/match")
def match(user=Depends(identity)):
    p = own_profile(user)
    if user["admin"] or not p:
        raise HTTPException(403, "Member profile required.")
    return rank_matches(p, directory(user))


class Review(BaseModel):
    status: Literal["approved", "rejected"]
    revision: UUID


def ensure_admin(user):
    if not user["admin"]:
        raise HTTPException(403, "Reviewer access required.")


@router.get("/reviews")
def reviews(user=Depends(identity)):
    ensure_admin(user)
    return table("GET", "fl_profiles", user, params={"status": "eq.pending", "order": "name"})


@router.patch("/reviews/{target}")
def review(target: UUID, data: Review, user=Depends(identity)):
    ensure_admin(user)
    result = table("PATCH", "fl_profiles", user, params={"id": "eq." + str(target), "status": "eq.pending", "revision": "eq." + str(data.revision)},
                   json={"status": data.status}, headers={"Prefer": "return=representation"})
    if not result:
        raise HTTPException(409, "Profile is no longer pending.")
    return result[0]


def member(user):
    if user["admin"]:
        raise HTTPException(403, "Member access required.")


@router.get("/contact")
def contact(user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_contacts", user, params={"user_id":"eq."+user["id"]})
    return rows[0] if rows else None


@router.put("/contact")
def enable_contact(user=Depends(identity)):
    member(user)
    if not own_profile(user) or not user["email"]:
        raise HTTPException(403, "Create a profile first.")
    existing = contact(user)
    if existing:
        table("PATCH", "fl_contacts", user, params={"user_id":"eq."+user["id"]},
              json={"email":user["email"]}, headers={"Prefer":"return=minimal"})
    else:
        table("POST", "fl_contacts", user, json={"user_id":user["id"],"email":user["email"]},
              headers={"Prefer":"return=minimal"})
    return {"ok":True}


@router.delete("/contact")
def disable_contact(user=Depends(identity)):
    member(user)
    table("DELETE", "fl_contacts", user, params={"user_id":"eq."+user["id"]})
    return {"ok":True}


@router.get("/connections")
def connections(user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_connections", user, params={
        "or": f'(founder_id.eq.{user["id"]},investor_id.eq.{user["id"]})',
        "order":"updated_at.desc"})
    peers = {p["id"]:p for p in directory(user)}
    # RLS is the authority: peers' contacts are invisible until both accept and remain approved.
    contacts = {r["user_id"]:r["email"] for r in table("GET","fl_contacts",user)}
    result = []
    for row in rows:
        peer_id = row["investor_id"] if row["founder_id"] == user["id"] else row["founder_id"]
        result.append({**row, "peer_id":peer_id, "peer":peers.get(peer_id),
                       "incoming":row["requester_id"] != user["id"],
                       "contact_email":contacts.get(peer_id) if row["status"] == "accepted" and peer_id in peers else None})
    return result


@router.post("/connections/{target}")
def request_connection(target: UUID, user=Depends(identity)):
    member(user)
    p = own_profile(user)
    if not p or p["status"] != "approved" or str(target) == user["id"]:
        raise HTTPException(403, "An approved profile is required.")
    peer = next((r for r in directory(user) if r["id"] == str(target) and r["role"] != p["role"]), None)
    if not peer:
        raise HTTPException(404, "Approved counterpart not found.")
    if not contact(user):
        raise HTTPException(409, "Enable contact sharing in Connections first.")
    founder, investor = (p, peer) if p["role"] == "Founder" else (peer, p)
    table("POST", "fl_connections", user, json={"founder_id":founder["id"],"investor_id":investor["id"],
          "requester_id":user["id"]}, headers={"Prefer":"return=minimal"})
    return {"ok":True}


class ConnectionAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["accepted","declined","withdrawn","revoked"]


@router.patch("/connections/{connection_id}")
def change_connection(connection_id: UUID, data: ConnectionAction, user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_connections", user, params={"id":"eq."+str(connection_id)})
    if not rows or user["id"] not in (rows[0]["founder_id"], rows[0]["investor_id"]):
        raise HTTPException(404, "Connection not found.")
    row = rows[0]
    outgoing = row["requester_id"] == user["id"]
    allowed = ({"withdrawn"} if outgoing else {"accepted","declined"}) if row["status"] == "pending" else {"revoked"} if row["status"] == "accepted" else set()
    if data.status not in allowed:
        raise HTTPException(409, "This connection action is not available.")
    if data.status == "accepted" and not contact(user):
        raise HTTPException(409, "Enable contact sharing first.")
    updated = table("PATCH", "fl_connections", user,
                    params={"id":"eq."+str(connection_id),"status":"eq."+row["status"]},
                    json={"status":data.status}, headers={"Prefer":"return=representation"})
    if not updated:
        raise HTTPException(409, "Connection changed. Refresh and try again.")
    return {"ok":True}


# --- Phase 5: Shared pitches, abuse reporting & admin analytics ---

class SharedPitchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(default="Shared Pitch", min_length=1, max_length=160)
    content: str = Field(min_length=1, max_length=30000)


@router.get("/connections/{connection_id}/pitch")
def get_shared_pitch(connection_id: UUID, user=Depends(identity)):
    member(user)
    rows = table("GET", "fl_shared_pitches", user, params={"connection_id": "eq." + str(connection_id)})
    return rows[0] if rows else None


@router.put("/connections/{connection_id}/pitch")
def share_pitch(connection_id: UUID, data: SharedPitchInput, user=Depends(identity)):
    member(user)
    p = own_profile(user)
    if not p or p["role"] != "Founder" or p["status"] != "approved":
        raise HTTPException(403, "An approved Founder profile is required to share a pitch.")
    rows = table("GET", "fl_connections", user, params={"id": "eq." + str(connection_id)})
    if not rows or rows[0]["founder_id"] != user["id"] or rows[0]["status"] != "accepted":
        raise HTTPException(404, "Accepted connection not found.")
    from datetime import datetime, timezone
    payload = {
        "connection_id": str(connection_id),
        "founder_id": user["id"],
        "investor_id": rows[0]["investor_id"],
        "title": data.title,
        "content": data.content,
        "shared_at": datetime.now(timezone.utc).isoformat(),
    }
    table("POST", "fl_shared_pitches", user, json=payload,
          headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
    return {"ok": True}


@router.delete("/connections/{connection_id}/pitch")
def unshare_pitch(connection_id: UUID, user=Depends(identity)):
    member(user)
    table("DELETE", "fl_shared_pitches", user, params={"connection_id": "eq." + str(connection_id), "founder_id": "eq." + user["id"]})
    return {"ok": True}


class ReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    target_id: UUID
    reason: Literal["spam", "misleading_info", "harassment", "inappropriate_content", "other"]
    details: str = Field(default="", max_length=1000)


@router.post("/reports")
def submit_report(data: ReportInput, user=Depends(identity)):
    member(user)
    if str(data.target_id) == user["id"]:
        raise HTTPException(400, "You cannot report your own profile.")
    table("POST", "fl_reports", user, json={
        "reporter_id": user["id"],
        "target_id": str(data.target_id),
        "reason": data.reason,
        "details": data.details,
    }, headers={"Prefer": "return=minimal"})
    return {"ok": True}


class ReportModeration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["reviewed", "dismissed"]
    resolution_note: str = Field(default="", max_length=500)


@router.get("/admin/reports")
def admin_reports(user=Depends(identity)):
    ensure_admin(user)
    return table("GET", "fl_reports", user, params={"order": "created_at.desc"})


@router.patch("/admin/reports/{report_id}")
def moderate_report(report_id: UUID, data: ReportModeration, user=Depends(identity)):
    ensure_admin(user)
    from datetime import datetime, timezone
    result = table("PATCH", "fl_reports", user,
                   params={"id": "eq." + str(report_id)},
                   json={**data.model_dump(), "updated_at": datetime.now(timezone.utc).isoformat()},
                   headers={"Prefer": "return=representation"})
    if not result:
        raise HTTPException(404, "Report not found.")
    return result[0]


@router.get("/admin/analytics")
def admin_analytics(user=Depends(identity)):
    ensure_admin(user)
    profiles = table("GET", "fl_profiles", user, params={"select": "role,status"})
    reports = table("GET", "fl_reports", user, params={"select": "status"})
    return {
        "profiles_total": len(profiles),
        "founders": sum(p["role"] == "Founder" for p in profiles),
        "investors": sum(p["role"] == "Investor" for p in profiles),
        "pending_profiles": sum(p["status"] == "pending" for p in profiles),
        "approved_profiles": sum(p["status"] == "approved" for p in profiles),
        "rejected_profiles": sum(p["status"] == "rejected" for p in profiles),
        "reports_total": len(reports),
        "open_reports": sum(r["status"] == "open" for r in reports),
    }
