"""Live workspace. Supabase verifies tokens and enforces database RLS."""
import os
from typing import Literal
from uuid import UUID

import requests
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, ConfigDict, field_validator

from backend.intelligence import rank_investors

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
    result = call("POST", "/auth/v1/signup", json=data.model_dump())
    return session_result(result)


@router.post("/login")
def login(data: Credentials):
    return session_result(call("POST", "/auth/v1/token?grant_type=password", json=data.model_dump()))


@router.post("/refresh")
def refresh(data: Refresh):
    return session_result(call("POST", "/auth/v1/token?grant_type=refresh_token", json=data.model_dump()))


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
    if not p or p["role"] != "Founder":
        raise HTTPException(403, "Founder account required.")
    return rank_investors(directory(user), p["description"], p["sector"], p["stage"], p["amount"])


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
