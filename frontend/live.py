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


def api(base, method, path, data=None, authenticated=True, *, raw=None, params=None):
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
        response = requests.request(method, base + path, json=data, headers=headers, data=raw, params=params, timeout=300 if raw is not None else 65)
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
                mode = st.radio("Account access", ["Sign in", "Register", "Recover password"], horizontal=True, label_visibility="collapsed")
                if mode == "Recover password":
                    heading("Reset your password", "We will send a password recovery link to your registered email.")
                    with st.form("recover_form", clear_on_submit=True, border=False):
                        rec_email = st.text_input("Email", placeholder="name@example.com")
                        rec_submit = st.form_submit_button("Send reset link", type="primary", use_container_width=True)
                    if rec_submit:
                        if "@" not in rec_email:
                            st.error("Enter a valid email address.")
                        else:
                            try:
                                res = api(base, "POST", "/account/recover", {"email": rec_email.strip()}, False)
                                st.success(res.get("message", "Password reset link sent if the account exists."))
                            except WorkspaceError as exc:
                                st.error(str(exc))
                    st.caption("Remembered your password? Switch to Sign in above.")
                    return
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
                if mode == "Sign in":
                    try:
                        oauth = api(base, "GET", "/account/oauth/google", authenticated=False)
                        if oauth.get("url"):
                            st.link_button("Continue with Google", oauth["url"], use_container_width=True)
                            st.caption("Google OAuth requires the Google provider to be enabled in Supabase Auth.")
                    except WorkspaceError:
                        pass
                if st.session_state.get("confirmation_sent"):
                    st.success("Check your inbox or spam for the confirmation link, then choose Sign in.")
                    with st.expander("Didn't receive the confirmation email?"):
                        resend_email = st.text_input("Resend to email", key="resend_email", placeholder="name@example.com")
                        if st.button("Resend confirmation link", use_container_width=True):
                            if "@" not in resend_email:
                                st.error("Enter a valid email address.")
                            else:
                                try:
                                    res = api(base, "POST", "/account/resend", {"email": resend_email.strip()}, False)
                                    st.success(res.get("message", "Confirmation link sent if eligible."))
                                except WorkspaceError as exc:
                                    st.error(str(exc))
                elif mode == "Register":
                    st.caption("New passwords are checked against known data breaches before registration. Only a short hash prefix is shared with the password-check service. Confirm your email before signing in.")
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
            admin_nav = st.sidebar.radio("Reviewer workspace", ["Profile review", "Abuse reports", "Analytics"])
            if admin_nav == "Abuse reports":
                render_reports(base)
                return
            if admin_nav == "Analytics":
                heading("Platform analytics", "Summary of reviewed profiles and moderation activity.")
                stats = api(base, "GET", "/account/admin/analytics")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Total profiles", stats["profiles_total"])
                m2.metric("Founders", stats["founders"])
                m3.metric("Investors", stats["investors"])
                m4.metric("Pending reports", stats["pending_reports"])
                m5, m6, m7 = st.columns(3)
                m5.metric("Approved", stats["approved_profiles"])
                m6.metric("Pending review", stats["pending_profiles"])
                m7.metric("Rejected", stats["rejected_profiles"])
                return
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
        nav = st.sidebar.radio("Workspace", ["My profile", "Discovery", "Connections", "Pitch Studio", "My reports"] if profile and profile["role"] == "Founder" else ["My profile", "Discovery", "Connections", "My reports"])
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
                minimum_amount = st.number_input("Minimum ticket (₹ lakh)", min_value=0.0, max_value=1000000.0, value=float(p.get("minimum_amount",0)), help="Investors only; founders leave this at zero.")
                st.caption("Investors may enter Remote, Anywhere or Remote-friendly as their location.")
                description = st.text_area("Public business summary or investment interests", p.get("description",""), max_chars=2000, height=130)
                st.caption("Keep sensitive information and contact details out of your public summary.")
                submit = st.form_submit_button("Submit for review", type="primary", use_container_width=True)
            if submit:
                api(base, "PUT", "/account/profile", dict(role=role,name=name,sector=sector,location=location,stage=stage,amount=amount,minimum_amount=minimum_amount if role == "Investor" else 0,description=description))
                st.rerun()
            return
        if nav == "My reports":
            heading("My reports", "Track the confidential reports you submitted.")
            rows = api(base,"GET","/account/reports")
            if not rows:
                st.info("No reports submitted.")
            for report in rows:
                with st.container(border=True):
                    st.subheader(report["reason"])
                    st.text(report["details"])
                    st.caption("Status: " + report["status"].title())
            return
        if nav == "Connections":
            render_connections(base, profile, me["email"])
            return
        if nav == "Pitch Studio":
            render_pitch(base)
            return
        heading("Discover " + ("investors" if profile["role"] == "Founder" else "founders"), "Browse reviewed profiles and save opportunities to your shortlist.")
        if profile["status"] != "approved":
            st.info("Your profile is awaiting review or needs revision. You can browse approved profiles.")
        saved = {s["target_id"] for s in api(base,"GET","/account/shortlist")}
        opposite = "Investor" if profile["role"] == "Founder" else "Founder"
        candidates = [p for p in api(base,"GET","/account/directory") if p["role"] == opposite]
        matches = api(base,"GET","/account/match")
        scores = {r["profile"]["id"]:r for r in matches}
        order = {r["profile"]["id"]:idx for idx,r in enumerate(matches)}
        candidates.sort(key=lambda p: order.get(p["id"],len(order)))
        connections = api(base,"GET","/account/connections")
        states = {c["peer_id"]:c for c in connections}
        opted_in = bool(api(base,"GET","/account/contact"))
        incoming = sum(c["incoming"] and c["status"] == "pending" for c in connections)
        if incoming:
            st.info(f"{incoming} incoming connection request(s). Open Connections to respond.")
        c1, c2, c3 = st.columns(3)
        c1.metric("Reviewed profiles", len(candidates))
        c2.metric("Saved profiles", sum(p["id"] in saved for p in candidates))
        c3.metric("Funding fit", sum(r["funding_compatible"] for r in matches))
        query = st.text_input("Search by name, sector or city", placeholder="Search profiles…").strip().casefold()
        f1, f2, f3 = st.columns(3)
        stage_filter = f1.selectbox("Stage filter", ["All", "Seed", "Early", "Growth"])
        only_saved = f2.checkbox("Shortlist only")
        funding_only = f3.checkbox("Funding range aligned only")
        visible = [p for p in candidates if query in (" ".join([p["name"],p["sector"],p["location"]])).casefold()
                   and (stage_filter == "All" or p["stage"] == stage_filter)
                   and (not only_saved or p["id"] in saved)
                   and (not funding_only or scores.get(p["id"], {}).get("funding_compatible", False))]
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
                    note = item.get("funding_note")
                    if item["funding_compatible"]:
                        st.success(note or "Funding range aligned")
                    else:
                        st.warning(note or "Funding ask is outside the stated investor range.")
                is_saved = p["id"] in saved
                if st.button("Remove from shortlist" if is_saved else "Save to shortlist", key="save_"+p["id"], use_container_width=True):
                    api(base,"DELETE" if is_saved else "PUT","/account/shortlist/"+p["id"])
                    st.rerun()
                connection = states.get(p["id"])
                if connection:
                    st.caption("Connection: " + connection["status"].title())
                elif st.button("Request connection", key="connect_"+p["id"], type="primary", use_container_width=True, disabled=not opted_in or profile["status"] != "approved"):
                    api(base,"POST","/account/connections/"+p["id"])
                    st.toast("Connection request sent.")
                    st.rerun()
                report_form(base, p["id"], "discovery")
        if not opted_in:
            st.caption("Enable contact sharing in Connections to request a secure handshake.")
    except WorkspaceError as exc:
        st.error(str(exc))



def render_connections(base, profile, email):
    heading("Connections", "Manage requests and mutual handshakes. Your contact stays private until a connection is accepted.")
    consent = api(base,"GET","/account/contact")
    with st.container(border=True):
        st.subheader("Contact privacy")
        if consent:
            st.success("Contact sharing enabled for accepted connections.")
            if st.button("Disable contact sharing", use_container_width=True):
                api(base,"DELETE","/account/contact")
                st.rerun()
        else:
            st.caption("Opt in to share your sign-in email with mutually accepted connections only.")
            st.text(email)
            if st.button("Enable contact sharing", type="primary", use_container_width=True):
                api(base,"PUT","/account/contact")
                st.rerun()
        st.caption("Disabling sharing or revoking a connection removes future access. Previously disclosed details cannot be recalled.")
    if st.button("Refresh connections"):
        st.rerun()
    rows = api(base,"GET","/account/connections")
    shares = {s["connection_id"]:s for s in api(base,"GET","/account/pitch-shares")} if rows else {}
    incoming = [r for r in rows if r["status"] == "pending" and r["incoming"]]
    outgoing = [r for r in rows if r["status"] == "pending" and not r["incoming"]]
    accepted = [r for r in rows if r["status"] == "accepted"]
    closed = [r for r in rows if r["status"] in ("declined","withdrawn","revoked")]
    a,b,c = st.columns(3)
    a.metric("Incoming requests",len(incoming))
    b.metric("Sent requests",len(outgoing))
    c.metric("Connected",len(accepted))
    tab_groups = [("Incoming",incoming),("Sent",outgoing),("Connected",accepted),("Closed",closed)]
    for tab, (label, group) in zip(st.tabs([x[0] for x in tab_groups]),tab_groups):
        with tab:
            if not group:
                st.info("No " + label.lower() + " connections.")
            for row in group:
                iname = row["id"]
                peer = row.get("peer")
                with st.container(border=True):
                    if peer:
                        show(peer)
                    else:
                        st.write("Profile currently unavailable")
                    st.caption("Status: " + row["status"].title())
                    render_shared_pitch(base, row, profile, shares.get(iname))
                    report_form(base, row["peer_id"], "connection_" + iname)
                    if row.get("contact_email"):
                        st.text("Shared email: " + row["contact_email"])
                    elif row["status"] == "accepted":
                        st.caption("Contact unavailable: profile review or contact sharing is inactive.")
                    if row["status"] == "pending":
                        actions = [("Accept","accepted"),("Decline","declined")] if row["incoming"] else [("Withdraw","withdrawn")]
                    elif row["status"] == "accepted":
                        actions = [("Revoke connection","revoked")]
                    else:
                        actions = []
                    for col, (button, status) in zip(st.columns(max(1,len(actions))),actions):
                        disabled = status == "accepted" and (not consent or not peer or profile["status"] != "approved")
                        if col.button(button,key=iname+status,disabled=disabled,type="primary" if status=="accepted" else "secondary",use_container_width=True):
                            api(base,"PATCH","/account/connections/"+iname,{"status":status})
                            st.toast("Connection updated.")
                            st.rerun()
    st.caption("Requests and status changes refresh when you open this page or select Refresh. No push notifications yet.")


def show(p):
    name = escape(str(p["name"]))
    role = escape(str(p["role"]))
    sector = escape(str(p["sector"]))
    location = escape(str(p["location"]))
    stage = escape(str(p["stage"]))
    amount = escape(str(p["amount"]))
    if p["role"] == "Investor":
        amount = escape(str(p.get("minimum_amount",0))) + "–" + amount
    description = escape(str(p["description"]))
    st.markdown(f"""<article class="live-person">
      <div class="person-top"><span class="avatar">{name[:1]}</span><span class="chip">{role}</span></div>
      <h3>{name}</h3><p class="person-meta">{sector} · {location}</p>
      <p class="person-description">{description}</p>
      <div class="person-details"><div><small>Stage</small><strong>{stage}</strong></div><div><small>{"Funding ask" if role == "Founder" else "Ticket range"}</small><strong>₹{amount} lakh</strong></div></div>
    </article>""", unsafe_allow_html=True)


def render_pitch(base):
    from frontend.pitch_inputs import GUIDE, extract_document
    heading("Pitch Studio", "Build your private pitch, review every fact, and save when ready.")
    if "live_draft" not in st.session_state:
        draft = api(base, "GET", "/account/draft") or {}
        st.session_state.update(live_source=draft.get("source",""), live_draft=draft.get("draft",""))
    mode = st.radio("Input method", ["Type or paste", "Record voice", "Upload document", "Guided questions"], horizontal=True)
    if mode == "Record voice":
        codes = {"Auto detect":None,"Hindi":"hi","English":"en","Bengali":"bn","Tamil":"ta","Telugu":"te",
                 "Marathi":"mr","Gujarati":"gu","Kannada":"kn","Malayalam":"ml","Punjabi":"pa"}
        language = st.selectbox("Spoken language", list(codes))
        audio = st.audio_input("Record your business idea")
        st.caption("Audio is sent to FounderLink's backend for local Whisper transcription. First use may download the model.")
        if audio and st.button("Transcribe recording"):
            with st.spinner("Transcribing…"):
                result = api(base,"POST","/account/pitch/transcribe",raw=audio.getvalue(),
                             params={"language":codes[language]} if codes[language] else {})
                st.session_state.live_source = result["text"][:20000]
                st.success("Review the transcript below.")
    elif mode == "Upload document":
        document = st.file_uploader("PDF or PPTX", type=["pdf","pptx"])
        if document and st.button("Extract document text"):
            try:
                st.session_state.live_source = extract_document(document.name, document.getvalue())
                st.success("Check the extracted text below.")
            except Exception:
                st.error("Could not import this file. Use a readable PDF or PPTX under 10 MB; scanned PDFs need OCR.")
    elif mode == "Guided questions":
        question = st.selectbox("What information would you like to add?", list(GUIDE))
        answer = st.text_area(GUIDE[question], key="live_guide_"+question, max_chars=2000)
        if st.button("Add answer to idea", disabled=not answer.strip()):
            addition = f"\n\n{question}: {answer.strip()}"
            if len(st.session_state.live_source) + len(addition) > 20000:
                st.warning("Your idea already has the maximum amount of text.")
            else:
                st.session_state.live_source += addition
    a,b = st.columns(2, gap="large")
    with a:
        st.subheader("Business idea")
        source = st.text_area("Describe your business", key="live_source", max_chars=20000, height=265,
                              placeholder="Who are your customers? What problem do you solve?")
        if st.button("Create editable template", disabled=not source.strip(), use_container_width=True):
            from backend.intelligence import local_pitch_template
            tpl = local_pitch_template(source)
            st.session_state.live_draft = tpl["pitch"][:30000]
            st.session_state.live_pitch_mode = "Local template"
            st.session_state.live_follow_ups = tpl.get("follow_up_questions", [])
        consent = st.checkbox("I agree to send this text to Google Gemini for pitch generation.")
        if st.button("Generate with Gemini", disabled=not consent or not source.strip(), use_container_width=True):
            with st.spinner("Preparing pitch…"):
                result = api(base,"POST","/account/pitch/generate",{"text":source,"use_ai":True})
                st.session_state.live_draft = result["pitch"][:30000]
                st.session_state.live_pitch_mode = result["mode"]
                st.session_state.live_follow_ups = result.get("follow_up_questions", [])
    with b:
        st.subheader("Pitch draft")
        if st.session_state.get("live_pitch_mode"):
            st.caption("Generation mode: " + st.session_state.live_pitch_mode)
        draft = st.text_area("Pitch draft", key="live_draft", height=265, max_chars=30000, label_visibility="collapsed")
        if st.button("Save private pitch", type="primary", disabled=not draft.strip(), use_container_width=True):
            api(base,"PUT","/account/draft",{"source":source,"draft":draft})
            st.success("Pitch saved.")
        if draft:
            st.download_button("Download pitch",draft,"founderlink-pitch.txt",use_container_width=True)
    if st.session_state.get("live_follow_ups"):
        with st.container(border=True):
            st.subheader("Follow-up questions to strengthen your pitch")
            st.caption("We never invent business statistics or funding details. Answer these to clarify missing information:")
            for q in st.session_state.live_follow_ups:
                st.markdown(f"- {q}")
    st.caption("Private drafts are never automatically shared. Review all amounts, currency and claims before sharing.")


def render_shared_pitch(base, row, profile, share):
    founder = profile["role"] == "Founder"
    if share:
        st.text_area("Shared pitch snapshot", value=share["brief"], disabled=True, key="shared_"+row["id"], height=150)
        if founder and st.button("Withdraw shared pitch",key="withdraw_pitch_"+row["id"]):
            api(base,"DELETE","/account/pitch-shares/"+row["id"])
            st.rerun()
    elif founder and row["status"] == "accepted" and row.get("peer") and profile["status"] == "approved":
        with st.expander("Share a redacted pitch"):
            brief = st.text_area("Pitch to share with this investor",key="brief_"+row["id"],max_chars=5000)
            st.caption("Only this accepted investor can read this snapshot while both profiles remain approved. Do not include sensitive details.")
            if st.button("Share this pitch",key="share_"+row["id"],disabled=not brief.strip()):
                api(base,"POST","/account/pitch-shares/"+row["id"],{"brief":brief})
                st.rerun()
    elif row["status"] == "accepted":
        st.caption("No pitch has been shared with you.")


def report_form(base, target, prefix):
    with st.expander("Report profile or conduct"):
        with st.form("report_"+prefix+"_"+target):
            reason = st.selectbox("Reason",["Spam","Misleading profile","Harassment","Other"])
            details = st.text_area("What happened?",max_chars=1000)
            submit = st.form_submit_button("Send private report")
        if submit:
            if not details.strip():
                st.warning("Describe what happened.")
            else:
                api(base,"POST","/account/reports/"+target,{"reason":reason,"details":details})
                st.success("Report sent to reviewers. The reported member cannot see it.")


def render_reports(base):
    heading("Abuse reports", "Review confidential reports and act on substantiated issues.")
    rows = api(base,"GET","/account/reports")
    pending = [r for r in rows if r["status"] == "pending"]
    st.metric("Pending reports",len(pending))
    for report in rows:
        with st.container(border=True):
            st.subheader(report["reason"])
            st.text(report["details"])
            st.caption("Target profile: " + report["target_id"] + " · " + report["status"].title())
            if report["status"] == "pending":
                a,b,c = st.columns(3)
                if a.button("Hide reported profile",key="hide_"+report["id"]):
                    api(base,"POST","/account/reports/"+report["id"]+"/hide-profile")
                    st.toast("Profile hidden; resolution is still pending.")
                    st.rerun()
                for col,label,status in [(b,"Resolve","resolved"),(c,"Dismiss","dismissed")]:
                    if col.button(label,key=status+report["id"]):
                        api(base,"PATCH","/account/reports/"+report["id"],{"status":status})
                        st.rerun()
    if not rows:
        st.info("No abuse reports.")
