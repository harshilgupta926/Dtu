"""Account workspace. Tokens stay in Streamlit server session state."""
import time
from html import escape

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


def heading(title, caption):
    st.markdown(f'<div class="live-heading"><h1>{escape(title)}</h1><p>{escape(caption)}</p></div>',
                unsafe_allow_html=True)


def status_panel(profile):
    status = profile.get("status", "new") if profile else "new"
    labels = {
        "new": ("Create your profile", "Complete the details that members will see after review."),
        "pending": ("Awaiting review", "Your profile is private until a reviewer approves it."),
        "approved": ("Profile approved", "Your public summary is visible to signed-in members. Changes require a new review."),
        "rejected": ("Revision needed", "Update the details and submit your profile again."),
    }
    title, note = labels.get(status, labels["new"])
    st.markdown(f'<div class="live-status {status if status in labels else "new"}"><span class="status-dot"></span><div><strong>{title}</strong><p>{note}</p></div></div>',
                unsafe_allow_html=True)


def login_screen(base):
    with st.container(key="auth_shell"):
        hero, access = st.columns([1.1, 1], gap="large", vertical_alignment="center")
        with hero:
            st.markdown("""
            <section class="auth-intro">
                <div class="auth-mark">✦</div>
                <h1>Build your next<br><em>connection.</em></h1>
                <p>Tell your business story and discover investors who match your goals.</p>
                <div class="auth-benefit"><span>↗</span><div><strong>Pitch Studio</strong><small>Draft privately and share when ready.</small></div></div>
                <div class="auth-benefit"><span>◎</span><div><strong>Investor discovery</strong><small>Compare funding fit and save relevant profiles.</small></div></div>
                <div class="auth-benefit"><span>✓</span><div><strong>Reviewed profiles</strong><small>Public summaries undergo review before discovery.</small></div></div>
            </section>""", unsafe_allow_html=True)
        with access:
            with st.container(key="auth_card"):
                mode = st.radio("Account access", ["Sign in", "Register"], horizontal=True, label_visibility="collapsed")
                heading("Welcome back" if mode == "Sign in" else "Create your account",
                        "Sign in to your workspace." if mode == "Sign in" else "Start with your email address and a password.")
                with st.form("login", clear_on_submit=True, border=False):
                    email = st.text_input("Email", placeholder="name@example.com")
                    password = st.text_input("Password (8+ characters)", type="password", placeholder="Enter password")
                    submitted = st.form_submit_button(mode, type="primary", use_container_width=True)
                if submitted:
                    if "@" not in email or len(password) < 8:
                        st.error("Enter a valid email and a password with at least 8 characters.")
                        return
                    try:
                        session = api(base, "POST", "/account/" + ("login" if mode == "Sign in" else "signup"),
                                      {"email": email.strip(), "password": password}, False)
                        if session.get("access_token"):
                            store_session(session)
                            st.rerun()
                        else:
                            st.session_state["confirmation_sent"] = True
                    except WorkspaceError as exc:
                        st.error(str(exc))
                if st.session_state.get("confirmation_sent"):
                    st.success("Check your inbox or spam for the confirmation link, then choose Sign in.")
                elif mode == "Register":
                    st.caption("You will confirm your email before signing in.")
                else:
                    st.caption("New here? Choose Register above.")
    st.markdown('<div class="live-foot">FounderLink · Team Tarot Coders</div>', unsafe_allow_html=True)


def render(base):
    with st.sidebar:
        st.markdown('<div class="brand"><div class="mark">✦</div><div><strong>Founder<span>Link</span></strong><small>ACCOUNT WORKSPACE</small></div></div>', unsafe_allow_html=True)
        st.button("Return to demo", on_click=switch_workspace, args=(False,), use_container_width=True)
    try:
        enabled = api(base, "GET", "/account/config", authenticated=False)["enabled"]
        if not enabled:
            st.title("Connect the account workspace")
            st.info("Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in the backend environment, then restart the API.")
            return
        if "live_session" not in st.session_state:
            login_screen(base)
            return
        me = api(base, "GET", "/account/me")
        with st.sidebar:
            st.markdown(f'<div class="live-account"><span class="avatar">{escape(me["email"][:1].upper())}</span><div><strong>{("Reviewer" if me["admin"] else (me["profile"] or {}).get("role", "Member"))}</strong><small>{escape(me["email"])}</small></div></div>', unsafe_allow_html=True)
            if st.button("Sign out", use_container_width=True):
                try:
                    api(base, "POST", "/account/logout")
                finally:
                    switch_workspace(True)
                st.rerun()
        profile = me["profile"]
        if me["admin"]:
            heading("Profile review", "Review business information before it becomes discoverable. Approval does not certify identity or investment quality.")
            pending = api(base, "GET", "/account/reviews")
            st.metric("Awaiting review", len(pending))
            if not pending:
                st.info("No profiles awaiting review.")
            for p in pending:
                with st.container(border=True):
                    show(p)
                    a,b = st.columns(2)
                    for col, status, label in [(a,"approved","Approve"),(b,"rejected","Reject")]:
                        if col.button(label, key=status+p["id"]):
                            api(base, "PATCH", "/account/reviews/"+p["id"], {"status":status,"revision":p["revision"]})
                            st.toast("Review saved.")
                            st.rerun()
            return
        nav = st.sidebar.radio("Workspace", ["My profile", "Discovery", "Pitch Studio"] if profile and profile["role"] == "Founder" else ["My profile", "Discovery"])
        if not profile or nav == "My profile":
            heading("Your business profile", "Manage the public details that other members can discover.")
            status_panel(profile)
            p = profile or {}
            with st.form("profile_form"):
                st.subheader("Business information")
                roles = ["Founder", "Investor"]
                a, b = st.columns(2)
                role = a.selectbox("Role", roles, index=roles.index(p.get("role", "Founder")), disabled=bool(profile))
                name = b.text_input("Business or organization name", p.get("name",""), max_chars=120)
                a, b = st.columns(2)
                sector = a.text_input("Sector", p.get("sector",""), max_chars=100)
                location = b.text_input("City / region", p.get("location",""), max_chars=120)
                st.divider()
                st.subheader("Funding preferences")
                stages = ["Seed","Early","Growth"]
                a, b = st.columns(2)
                stage = a.selectbox("Funding stage", stages, index=stages.index(p.get("stage","Seed")))
                amount = b.number_input("Funding ask / investor limit (₹ lakh)", min_value=0.01, max_value=1000000.0, value=float(p.get("amount",25)))
                description = st.text_area("Public business summary or investment interests", p.get("description",""), max_chars=2000, height=130)
                st.caption("Keep sensitive information and contact details out of your public summary.")
                submit = st.form_submit_button("Submit for review", type="primary", use_container_width=True)
            if submit:
                api(base, "PUT", "/account/profile", dict(role=role,name=name,sector=sector,location=location,stage=stage,amount=amount,description=description))
                st.rerun()
            return
        if nav == "Pitch Studio":
            heading("Pitch Studio", "Your private workspace for preparing and saving an investor pitch.")
            if "live_draft" not in st.session_state:
                draft = api(base, "GET", "/account/draft") or {}
                st.session_state.update(live_source=draft.get("source",""), live_draft=draft.get("draft",""))
            a, b = st.columns(2, gap="large")
            with a:
                st.subheader("Business idea")
                source = st.text_area("Describe your business", key="live_source", max_chars=20000, height=265, placeholder="Who are your customers? What problem do you solve?")
                if st.button("Create editable template", disabled=not source.strip(), use_container_width=True):
                    st.session_state.live_draft = "Business concept:\n" + source + "\n\nProblem: [confirm]\nSolution: [confirm]\nTarget market: [confirm]\nFunding ask: [confirm]\nNext steps: [confirm]"
            with b:
                st.subheader("Pitch draft")
                draft = st.text_area("Pitch draft", key="live_draft", height=265, max_chars=30000, label_visibility="collapsed")
                if st.button("Save private pitch", type="primary", disabled=not draft.strip(), use_container_width=True):
                    api(base,"PUT","/account/draft",{"source":source,"draft":draft})
                    st.success("Pitch saved.")
                if draft:
                    st.download_button("Download pitch",draft,"founderlink-pitch.txt",use_container_width=True)
            st.caption("Only you can view your saved draft. This editable template is generated locally.")
            return
        heading("Discover " + ("investors" if profile["role"] == "Founder" else "founders"), "Browse reviewed profiles and save opportunities to your shortlist.")
        if profile["status"] != "approved":
            st.info("Your profile is awaiting review or needs revision. You can browse approved profiles.")
        saved = {s["target_id"] for s in api(base,"GET","/account/shortlist")}
        opposite = "Investor" if profile["role"] == "Founder" else "Founder"
        candidates = [p for p in api(base,"GET","/account/directory") if p["role"] == opposite]
        scores = {}
        if profile["role"] == "Founder":
            scores = {r["profile"]["id"]:r for r in api(base,"GET","/account/match")}
            candidates.sort(key=lambda p: -scores.get(p["id"],{}).get("score",0))
        c1, c2 = st.columns(2)
        c1.metric("Reviewed profiles", len(candidates))
        c2.metric("Saved profiles", sum(p["id"] in saved for p in candidates))
        query = st.text_input("Search by name, sector or city", placeholder="Search profiles…").strip().casefold()
        only_saved = st.checkbox("Shortlist only")
        visible = [p for p in candidates if query in (" ".join([p["name"],p["sector"],p["location"]])).casefold() and (not only_saved or p["id"] in saved)]
        if not visible:
            st.info("No reviewed profiles match your search.")
        for idx, p in enumerate(visible):
            if idx % 2 == 0:
                cols = st.columns(2, gap="medium")
            with cols[idx % 2].container(border=True):
                show(p)
                if p["id"] in scores:
                    item = scores[p["id"]]
                    st.progress(item["score"]/100, text=f'{item["score"]}/100 criteria score')
                    st.caption(" · ".join(item["reasons"]))
                    if p["amount"] < profile["amount"]:
                        st.warning("Funding ask exceeds this investor's stated limit.")
                is_saved = p["id"] in saved
                if st.button("Remove from shortlist" if is_saved else "Save to shortlist", key="save_"+p["id"], use_container_width=True):
                    api(base,"DELETE" if is_saved else "PUT","/account/shortlist/"+p["id"])
                    st.rerun()
    except WorkspaceError as exc:
        st.error(str(exc))


def show(p):
    name = escape(str(p["name"]))
    role = escape(str(p["role"]))
    sector = escape(str(p["sector"]))
    location = escape(str(p["location"]))
    stage = escape(str(p["stage"]))
    amount = escape(str(p["amount"]))
    description = escape(str(p["description"]))
    st.markdown(f"""<article class="live-person">
      <div class="person-top"><span class="avatar">{name[:1]}</span><span class="chip">{role}</span></div>
      <h3>{name}</h3><p class="person-meta">{sector} · {location}</p>
      <p class="person-description">{description}</p>
      <div class="person-details"><div><small>Stage</small><strong>{stage}</strong></div><div><small>{"Funding ask" if role == "Founder" else "Funding limit"}</small><strong>₹{amount} lakh</strong></div></div>
    </article>""", unsafe_allow_html=True)
