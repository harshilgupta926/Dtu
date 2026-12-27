"""Account workspace. Tokens stay in Streamlit server session state."""
import time

import requests
import streamlit as st


class WorkspaceError(Exception):
    pass


def switch_workspace(live):
    # Prevent account drafts, tokens, or widgets leaking between workspaces.
    st.session_state.clear()
    st.session_state.live_workspace = live


def store_session(session):
    st.session_state.live_session = session
    st.session_state.live_expiry = time.time() + session.get("expires_in", 3600)


def api(base, method, path, data=None, authenticated=True):
    headers = {}
    if authenticated:
        session = st.session_state.get("live_session", {})
        if time.time() + 60 >= st.session_state.get("live_expiry", 0):
            try:
                fresh = api(base, "POST", "/account/refresh", {"refresh_token": session["refresh_token"]}, False)
                store_session(fresh)
                session = fresh
            except (WorkspaceError, KeyError):
                switch_workspace(True)
                st.rerun()
        headers["Authorization"] = "Bearer " + session["access_token"]
    try:
        response = requests.request(method, base + path, json=data, headers=headers, timeout=65)
        if response.status_code == 401 and authenticated:
            switch_workspace(True)
            st.rerun()
        if not response.ok:
            detail = response.json().get("detail", "")
            raise WorkspaceError(detail if isinstance(detail, str) else "Check the supplied fields.")
        return response.json()
    except (requests.RequestException, ValueError):
        raise WorkspaceError("Unable to reach FounderLink's backend.")


def render(base):
    with st.sidebar:
        st.markdown("## FounderLink")
        st.caption("Account workspace")
        st.button("Return to demo", on_click=switch_workspace, args=(False,), use_container_width=True)
    try:
        enabled = api(base, "GET", "/account/config", authenticated=False)["enabled"]
        if not enabled:
            st.title("Connect the account workspace")
            st.info("Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the backend environment, then restart the API.")
            return
        if "live_session" not in st.session_state:
            st.title("Your FounderLink account")
            st.caption("Create an account, build your business profile and discover reviewed opportunities.")
            mode = st.radio("Account access", ["Sign in", "Register"], horizontal=True)
            with st.form("login", clear_on_submit=True):
                email = st.text_input("Email")
                password = st.text_input("Password (8+ characters)", type="password")
                submitted = st.form_submit_button(mode, type="primary")
            if submitted:
                session = api(base, "POST", "/account/" + ("login" if mode == "Sign in" else "signup"),
                              {"email": email.strip(), "password": password}, False)
                if session.get("access_token"):
                    store_session(session)
                    st.rerun()
                else:
                    st.success("Check your inbox for a confirmation link, then return to sign in.")
            return
        me = api(base, "GET", "/account/me")
        with st.sidebar:
            st.write(me["email"])
            if st.button("Sign out", use_container_width=True):
                try:
                    api(base, "POST", "/account/logout")
                finally:
                    switch_workspace(True)
                st.rerun()
        profile = me["profile"]
        if me["admin"]:
            st.title("Profile review")
            st.caption("Review the business information. Approval does not certify identity or investment quality.")
            pending = api(base, "GET", "/account/reviews")
            if not pending:
                st.info("No profiles awaiting review.")
            for p in pending:
                with st.container(border=True):
                    show(p)
                    a,b = st.columns(2)
                    for col, status, label in [(a,"approved","Approve"),(b,"rejected","Reject")]:
                        if col.button(label, key=status+p["id"]):
                            api(base, "PATCH", "/account/reviews/"+p["id"], {"status":status,"revision":p["revision"]})
                            st.rerun()
            return
        nav = st.sidebar.radio("Workspace", ["My profile", "Discovery", "Pitch Studio"] if profile and profile["role"] == "Founder" else ["My profile", "Discovery"])
        if not profile or nav == "My profile":
            st.title("Your business profile")
            st.caption("Only approved profiles are discoverable. Keep this summary public-safe. Editing sends the profile back for review.")
            if profile:
                st.info("Review status: " + profile["status"].capitalize())
            p = profile or {}
            with st.form("profile_form"):
                roles = ["Founder", "Investor"]
                role = st.selectbox("Role", roles, index=roles.index(p.get("role", "Founder")), disabled=bool(profile))
                name = st.text_input("Business or organization name", p.get("name",""), max_chars=120)
                sector = st.text_input("Sector", p.get("sector",""), max_chars=100)
                location = st.text_input("City / region", p.get("location",""), max_chars=120)
                stages = ["Seed","Early","Growth"]
                stage = st.selectbox("Funding stage", stages, index=stages.index(p.get("stage","Seed")))
                amount = st.number_input("Funding ask / investor limit (₹ lakh)", min_value=0.01, max_value=1000000.0, value=float(p.get("amount",25)))
                description = st.text_area("Public business summary or investment interests", p.get("description",""), max_chars=2000)
                submit = st.form_submit_button("Submit for review", type="primary")
            if submit:
                api(base, "PUT", "/account/profile", dict(role=role,name=name,sector=sector,location=location,stage=stage,amount=amount,description=description))
                st.rerun()
            return
        if nav == "Pitch Studio":
            st.title("Your private pitch")
            st.caption("Your saved draft is visible only to you. The template is generated locally.")
            if "live_draft" not in st.session_state:
                draft = api(base, "GET", "/account/draft") or {}
                st.session_state.update(live_source=draft.get("source",""), live_draft=draft.get("draft",""))
            source = st.text_area("Describe your business", key="live_source", max_chars=20000)
            if st.button("Create editable template", disabled=not source.strip()):
                st.session_state.live_draft = "Business concept:\n" + source + "\n\nProblem: [confirm]\nSolution: [confirm]\nTarget market: [confirm]\nFunding ask: [confirm]\nNext steps: [confirm]"
            draft = st.text_area("Pitch draft", key="live_draft", height=260, max_chars=30000)
            if st.button("Save private pitch", type="primary", disabled=not draft.strip()):
                api(base,"PUT","/account/draft",{"source":source,"draft":draft})
                st.success("Pitch saved.")
            if draft:
                st.download_button("Download pitch",draft,"founderlink-pitch.txt")
            return
        st.title("Discover reviewed profiles")
        if profile["status"] != "approved":
            st.info("Your profile is awaiting review or needs revision. You can browse approved profiles.")
        saved = {s["target_id"] for s in api(base,"GET","/account/shortlist")}
        opposite = "Investor" if profile["role"] == "Founder" else "Founder"
        candidates = [p for p in api(base,"GET","/account/directory") if p["role"] == opposite]
        scores = {}
        if profile["role"] == "Founder":
            scores = {r["profile"]["id"]:r for r in api(base,"GET","/account/match")}
            candidates.sort(key=lambda p: -scores.get(p["id"],{}).get("score",0))
        query = st.text_input("Search by name, sector or city").strip().casefold()
        only_saved = st.checkbox("Shortlist only")
        visible = [p for p in candidates if query in (" ".join([p["name"],p["sector"],p["location"]])).casefold() and (not only_saved or p["id"] in saved)]
        if not visible:
            st.info("No reviewed profiles match your search.")
        for p in visible:
            with st.container(border=True):
                show(p)
                if p["id"] in scores:
                    item = scores[p["id"]]
                    st.progress(item["score"]/100, text=f'{item["score"]}/100 criteria score')
                    st.caption(" · ".join(item["reasons"]))
                    if p["amount"] < profile["amount"]:
                        st.warning("Funding ask exceeds this investor's stated limit.")
                is_saved = p["id"] in saved
                if st.button("Remove from shortlist" if is_saved else "Save to shortlist", key="save_"+p["id"]):
                    api(base,"DELETE" if is_saved else "PUT","/account/shortlist/"+p["id"])
                    st.rerun()
    except WorkspaceError as exc:
        st.error(str(exc))


def show(p):
    st.subheader(p["name"])
    st.caption(f'{p["role"]} · {p["sector"]} · {p["location"]} · {p["stage"]} · ₹{p["amount"]} lakh')
    st.write(p["description"])
