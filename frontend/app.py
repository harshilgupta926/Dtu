"""FounderLink Streamlit demo."""
from __future__ import annotations

import html
import os
from pathlib import Path
import requests
import streamlit as st

st.set_page_config(page_title="FounderLink · Where ideas meet opportunity", page_icon="✦", layout="wide")
st.markdown("<style>" + (Path(__file__).parent / "styles.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)

from frontend.live import render as render_live, switch_workspace

if st.session_state.get("live_workspace"):
    render_live(os.getenv("FOUNDERLINK_API", "http://127.0.0.1:8000").rstrip("/"))
    st.stop()

def esc(value):
    return html.escape(str(value), quote=True)

def navigate(destination):
    st.session_state.page = destination
    st.rerun()

def select_page(destination):
    st.session_state.page = destination

def profile_card(p):
    name = esc(p.get("name", "Unknown"))
    sector = esc(p.get("sector", "General"))
    location = esc(p.get("location", "Unknown"))
    description = esc(p.get("description", ""))
    stage = esc(p.get("stage", "Not specified"))
    amount = esc(p.get("amount", "—"))
    role_name = esc(p.get("role", "Member"))
    return f"""<article class="profile-card">
    <div class="profile-header"><span class="avatar">{name[:1]}</span><span class="chip">{role_name}</span></div>
    <h3>{name}</h3><div class="muted">{sector} · {location}</div><p>{description}</p>
    <div class="profile-foot"><div><small>STAGE</small><b>{stage}</b></div><div><small>{("ASK" if role_name == "Founder" else "LIMIT")}</small><b>₹{amount}L</b></div></div>
    </article>"""

with st.sidebar:
    st.markdown('<div class="brand"><div class="mark">✦</div><div><strong>Founder<span>Link</span></strong><small>TAROT CODERS / DEMO WORKSPACE</small></div></div>', unsafe_allow_html=True)
    st.markdown('<div class="sidebar-heading">EXPERIENCE AS</div>', unsafe_allow_html=True)
    role = st.selectbox("Demo role", ["Founder", "Investor", "Admin"], label_visibility="collapsed")
    st.markdown('<div class="sidebar-heading">WORKSPACE</div>', unsafe_allow_html=True)
    if "page" not in st.session_state:
        st.session_state.page = "Overview"
    for route, title in [("Overview", "Overview"), ("Discovery", "Discovery"), ("Handshake Demo", "Handshake Demo"), ("Pitch Studio", "Pitch Studio")]:
        st.button(title, key="nav_"+route, type="primary" if st.session_state.page == route else "secondary", use_container_width=True, on_click=select_page, args=(route,))
    st.button("Open account workspace", on_click=switch_workspace, args=(True,), use_container_width=True)
    st.markdown('<div class="sidebar-note"><i class="pulse"></i> DEMO ENVIRONMENT<small>Fictional accounts and sample profiles. No actual verification or investment transactions.</small></div>', unsafe_allow_html=True)

if not st.session_state.get("founderlink_splash_seen"):
    st.markdown('<div class="splash" aria-hidden="true"><div class="splash-inner"><div class="splash-symbol">✦</div><div class="splash-name">FounderLink</div><div class="splash-caption">WHERE IDEAS MEET OPPORTUNITY</div><div class="splash-track"><span></span></div></div></div>', unsafe_allow_html=True)
    st.session_state.founderlink_splash_seen = True

api_url = os.getenv("FOUNDERLINK_API", "http://127.0.0.1:8000").rstrip("/")

with st.spinner("Loading the FounderLink demo…"):
    try:
        response = requests.get(os.getenv("FOUNDERLINK_API", "http://127.0.0.1:8000").rstrip("/") + "/profiles", timeout=4)
        response.raise_for_status()
        profiles = response.json()
        if not isinstance(profiles, list):
            raise ValueError("Invalid API response")
    except (requests.RequestException, ValueError):
        st.error("Backend unavailable. Start FastAPI on port 8000, then reload.")
        st.stop()

founders = [p for p in profiles if p.get("role") == "Founder"]
investors = [p for p in profiles if p.get("role") == "Investor"]
sectors = sorted({p.get("sector", "Other") for p in profiles})
st.markdown('<div class="topbar"><span><i class="pulse"></i> FOUNDERLINK WORKSPACE</span><span>HACKATHON MVP · SAMPLE DATA</span></div>', unsafe_allow_html=True)

saved = st.session_state.setdefault("saved_" + role, set())


def toggle_saved(name):
    saved.symmetric_difference_update({name})


def show_profile(p, context):
    st.markdown(profile_card(p), unsafe_allow_html=True)
    if role != "Admin":
        name = p["name"]
        st.button("Remove from shortlist" if name in saved else "Save to shortlist",
                  key=context + name, on_click=toggle_saved, args=(name,))


def open_example(p, ask):
    st.session_state.update(page="Pitch Studio", source_text=p["description"],
                            sector_input=p["sector"], stage_input=p["stage"],
                            ask_input=float(ask))
    for key in ("ai_pitch", "matches", "match_inputs"):
        st.session_state.pop(key, None)


if st.session_state.page == "Overview":
    if role == "Founder" and founders and investors:
        st.markdown('<div class="intro"><h1>Find your investor fit</h1>'
                    '<p>Try a sample business or bring your own pitch.</p></div>',
                    unsafe_allow_html=True)
        left, right = st.columns([1.25, 1])
        with left:
            choice = st.selectbox("Sample business", [p["name"] for p in founders])
            example = next(p for p in founders if p["name"] == choice)
        with right:
            ask = st.number_input("Funding ask (₹ lakh)", 1, 1000000,
                                  int(example["amount"]), key="ask_" + choice)
        try:
            response = requests.post(api_url + "/match", json={
                "text": example["description"], "sector": example["sector"],
                "stage": example["stage"], "funding": ask}, timeout=5)
            response.raise_for_status()
            ranked = response.json()
        except (requests.RequestException, ValueError):
            ranked = []
            st.warning("Matching is temporarily unavailable. You can still draft a pitch.")
        if ranked:
            best = ranked[0]
            partner = best["profile"]
            score = int(best["score"])
            st.markdown(f"""<section class="pair">
            <div><small>FOUNDER</small><h2>{esc(choice)}</h2>
            <p>{esc(example['description'])}</p><b>{esc(example['location'])} · {esc(example['stage'])} · ₹{ask}L ask</b></div>
            <div class="dial" style="--score:{score}%"><div><strong>{score}</strong><small>OUT OF 100</small></div></div>
            <div><small>TOP INVESTOR MATCH</small><h2>{esc(partner['name'])}</h2>
            <p>{esc(partner['description'])}</p><b>{esc(partner['location'])} · {esc(partner['stage'])} · ₹{partner['amount']}L limit</b></div>
            </section>""", unsafe_allow_html=True)
            st.caption("Criteria score only. It does not predict funding.")
        a, b = st.columns(2)
        a.button("Create your pitch", type="primary", on_click=select_page,
                 args=("Pitch Studio",), use_container_width=True)
        b.button("Use sample in Pitch Studio", on_click=open_example,
                 args=(example, ask), use_container_width=True)
        if ranked:
            st.subheader("Compare investors")
            st.caption("Sector 45 · Stage 20 · Funding 25 · Shared keywords up to 10 points")
            for item in ranked:
                p = item["profile"]
                gap = ask - p["amount"]
                funding = f"₹{gap}L over limit" if gap > 0 else "Within limit"
                st.markdown(f"""<div class="compare"><div><strong>{esc(p['name'])}</strong>
                <p>{esc(p['sector'])} · {esc(p['stage'])} · ₹{p['amount']}L limit</p></div>
                <span class="{'over' if gap > 0 else 'within'}">{funding}</span>
                <b>{int(item['score'])}/100</b></div>""", unsafe_allow_html=True)
            with st.expander("How did each investor score?"):
                for item in ranked:
                    st.write(item["profile"]["name"], " · ".join(item["reasons"]))
    else:
        st.title("Founder discovery" if role == "Investor" else "Network overview")
        st.caption("Fictional profiles · " + str(len(founders)) + " founders · " +
                   str(len(investors)) + " investors")
        if role == "Admin":
            st.info("Read-only preview. Verification and moderation are pending.")
        st.button("Open discovery", type="primary", on_click=select_page, args=("Discovery",))
        for col, p in zip(st.columns(2), founders[:2]):
            with col:
                show_profile(p, "overview")

elif st.session_state.page == "Discovery":
    st.markdown('<div class="section-heading"><span>EXPLORE / PEOPLE</span><h2>Discover your next connection</h2><p>Real relationships begin with aligned interests. All profiles shown are fictional.</p></div>',unsafe_allow_html=True)
    c1,c2 = st.columns([1,2])
    with c1: sector = st.selectbox("Sector",["All sectors"]+sectors)
    with c2: query = st.text_input("Search profiles",placeholder="Name, city, sector or idea…")
    target = {"Founder":"Investor","Investor":"Founder"}.get(role)
    visible = [p for p in profiles if (not target or p.get("role")==target) and (sector=="All sectors" or p.get("sector")==sector) and query.casefold() in " ".join(map(str,p.values())).casefold()]
    if role != "Admin":
        if st.checkbox(f"Shortlist only ({len(saved)})"):
            visible = [p for p in visible if p["name"] in saved]
        st.caption("Shortlists are private to this browser session and demo role.")
    st.markdown(f'<div class="result-label">SHOWING {len(visible)} DEMO PROFILE(S)</div>',unsafe_allow_html=True)
    if not visible: st.info("No matching profiles. Try another sector or search term.")
    for i in range(0,len(visible),2):
        cols = st.columns(2)
        for col,p in zip(cols,visible[i:i+2]):
            with col: show_profile(p, "discovery")
    st.caption("Try the simulated mutual connection in Handshake Demo. Personalized matching is available in Pitch Studio.")

elif st.session_state.page == "Handshake Demo":
    from backend.matching import rank_matches
    st.markdown('<div class="intro"><h1>Secure handshake</h1><p>Experience both sides of a connection using fictional sample profiles.</p></div>', unsafe_allow_html=True)
    st.info("Simulation only. No account, message or actual contact information is used.")
    if role == "Admin":
        st.info("Choose Founder or Investor in the sidebar to participate.")
    elif founders and investors:
        a, b = st.columns(2)
        founder_name = a.selectbox("Sample founder", [p["name"] for p in founders])
        investor_name = b.selectbox("Sample investor", [p["name"] for p in investors])
        founder = dict(next(p for p in founders if p["name"] == founder_name), id=founder_name, status="approved")
        investor = dict(next(p for p in investors if p["name"] == investor_name), id=investor_name, status="approved")
        match = rank_matches(founder, [investor])[0]
        with a:
            st.markdown(profile_card(founder), unsafe_allow_html=True)
        with b:
            st.markdown(profile_card(investor), unsafe_allow_html=True)
        st.progress(match["score"]/100, text=f'{match["score"]:g}% criteria match')
        st.caption(" · ".join(match["reasons"]))
        if match["funding_compatible"]:
            st.success("Funding range aligned")
        else:
            st.warning("Funding range not aligned")
        pairs = st.session_state.setdefault("demo_handshakes", {})
        pair = (founder_name, investor_name)
        record = pairs.get(pair, {"status":"new","sender":None})
        status = record["status"]
        st.subheader("Connection status")
        st.markdown("**" + status.title() + "**")
        if status == "new":
            if st.button("Send simulated request", type="primary", use_container_width=True):
                pairs[pair] = {"status":"pending","sender":role}
                st.rerun()
        elif status == "pending":
            st.warning("Contact details locked until the other side accepts.")
            if record["sender"] == role:
                st.caption("Switch to the other role using the sidebar to respond.")
                if st.button("Withdraw simulated request"):
                    pairs[pair] = dict(record,status="withdrawn")
                    st.rerun()
            else:
                c,d = st.columns(2)
                if c.button("Accept simulated request",type="primary"):
                    pairs[pair] = dict(record,status="accepted")
                    st.rerun()
                if d.button("Decline simulated request"):
                    pairs[pair] = dict(record,status="declined")
                    st.rerun()
        elif status == "accepted":
            st.success("Mutual handshake complete. Sample contact unlocked.")
            st.text("demo-founder@example.invalid" if role == "Investor" else "demo-investor@example.invalid")
            if st.button("Revoke simulated connection"):
                pairs[pair] = dict(record,status="revoked")
                st.rerun()
        else:
            st.caption("Contact details locked.")
        if st.button("Reset this simulation"):
            pairs.pop(pair,None)
            st.rerun()

else:
    st.markdown('<div class="section-heading"><span>CREATE / PITCH STUDIO</span><h2>Turn your vision into a pitch</h2><p>Structure your business idea. Create manually, speak in your language, or import a pitch document.</p></div>',unsafe_allow_html=True)
    if role != "Founder":
        st.info("Select the Founder demo role in the sidebar to create a pitch.")
        st.stop()

    st.caption("If Gemini is configured, generating a pitch sends your text to Google. Use sample data.")
    mode = st.radio("Input method", ["Type or paste", "Record voice", "Upload document"], horizontal=True)
    if mode == "Record voice":
        language = st.selectbox("Spoken language", ["Auto detect", "Hindi", "English", "Bengali", "Tamil", "Telugu", "Marathi", "Gujarati", "Kannada", "Malayalam", "Punjabi"])
        codes = {"Hindi":"hi","English":"en","Bengali":"bn","Tamil":"ta","Telugu":"te","Marathi":"mr","Gujarati":"gu","Kannada":"kn","Malayalam":"ml","Punjabi":"pa"}
        audio = st.audio_input("Record your business idea")
        if audio and st.button("Transcribe recording"):
            with st.spinner("Transcribing locally; first use may download the Whisper model…"):
                try:
                    params = {"language":codes[language]} if language in codes else {}
                    r = requests.post(api_url + "/transcribe", params=params, data=audio.getvalue(), timeout=300)
                    r.raise_for_status()
                    st.session_state["source_text"] = r.json()["text"]
                except (requests.RequestException, ValueError, KeyError):
                    st.error("Transcription failed. Check backend logs and Whisper installation.")
    elif mode == "Upload document":
        document = st.file_uploader("Pitch document", type=["pdf","pptx"])
        if document and st.button("Extract document text"):
            try:
                if document.size > 10 * 1024 * 1024:
                    raise ValueError("Document exceeds 10 MB")
                if document.name.lower().endswith(".pdf"):
                    from pypdf import PdfReader
                    reader = PdfReader(document)
                    extracted = "\n".join(page.extract_text() or "" for page in reader.pages[:50])
                else:
                    from pptx import Presentation
                    deck = Presentation(document)
                    extracted = "\n".join(shape.text for slide in list(deck.slides)[:50] for shape in slide.shapes if shape.has_text_frame)
                st.session_state["source_text"] = extracted[:20000]
                if not extracted.strip():
                    st.warning("No extractable text. Scanned documents need OCR, which is not included.")
            except Exception:
                st.error("Could not extract this document. Use a readable PDF or PPTX under 10 MB.")
    source = st.text_area("Review or enter your idea", key="source_text", max_chars=20000, height=150)
    if st.button("Generate structured pitch", type="primary"):
        st.session_state.pop("matches", None)
        st.session_state.pop("match_inputs", None)
        if not source.strip():
            st.warning("Enter your idea first.")
        else:
            with st.spinner("Preparing your pitch…"):
                try:
                    r = requests.post(api_url + "/pitch/generate", json={"text":source}, timeout=60)
                    r.raise_for_status()
                    result = r.json()
                    st.session_state["ai_pitch"] = result["pitch"]
                    st.session_state["draft_source"] = source
                    st.session_state["pitch_mode"] = result["mode"]
                except (requests.RequestException, ValueError, KeyError):
                    st.error("Pitch generation failed. Check backend configuration.")
    if "ai_pitch" in st.session_state:
        st.caption("Generation mode: " + st.session_state["pitch_mode"] + ". Review all facts before sharing.")
        draft = st.text_area("Edit generated pitch", key="ai_pitch", height=300)
        st.download_button("Download generated pitch", draft, "founderlink-ai-pitch.txt")
        st.markdown("#### Find aligned investors")
        a,b,d = st.columns(3)
        with a: match_sector = st.selectbox("Business sector", sorted(set(sectors) | {"Other"}), key="sector_input")
        with b: match_stage = st.selectbox("Business stage", ["Seed","Early","Growth"], key="stage_input")
        with d: match_funding = st.number_input("Funding ask (₹ lakh)", min_value=0.0, max_value=1000000.0, key="ask_input")
        match_inputs = (source, draft, match_sector, match_stage, match_funding)
        if st.session_state.get("match_inputs") != match_inputs:
            st.session_state.pop("matches", None)
        changed = source != st.session_state.get("draft_source", source)
        if changed:
            st.warning("Your idea changed. Download any edits you want to keep, then regenerate the pitch to match.")
        if st.button("Find investor matches", disabled=changed or not draft.strip()):
            st.session_state.pop("matches", None)
            try:
                r = requests.post(api_url + "/match", json={"text":draft,"sector":match_sector,"stage":match_stage,"funding":match_funding}, timeout=15)
                r.raise_for_status()
                st.session_state["matches"] = r.json()
                st.session_state["match_inputs"] = match_inputs
            except (requests.RequestException, ValueError):
                st.error("Matching unavailable.")
        for item in st.session_state.get("matches", []):
            show_profile(item["profile"], "match")
            st.progress(item["score"]/100, text=f'{item["score"]}/100 criteria score')
            st.caption(" · ".join(item["reasons"]))
        st.caption("Demo criteria score, not a probability of funding. Semantic matching is planned.")
    st.divider()
    with st.expander("Write a pitch manually"):
        with st.form("pitch"):
            st.markdown("#### Tell us what you're building")
            name=st.text_input("Business name",placeholder="e.g. GreenRoots")
            problem=st.text_area("What problem are you solving?",placeholder="Describe what customers struggle with…")
            solution=st.text_area("How does your solution work?",placeholder="Explain the value you create…")
            funding=st.number_input("Funding required (₹ lakh)",min_value=0.0,step=1.0)
            submitted=st.form_submit_button("Preview your pitch →",type="primary",use_container_width=True)
        if submitted:
            if not all(x.strip() for x in (name,problem,solution)):
                st.warning("Complete all text fields.")
            else:
                st.session_state["pitch"]=f"{name.strip()}\n\nProblem: {problem.strip()}\n\nSolution: {solution.strip()}\n\nFunding required: ₹{funding:g} lakh"
                st.success("Your draft is ready below.")
        if "pitch" in st.session_state:
            st.markdown('<div class="result-label">PITCH PREVIEW</div>',unsafe_allow_html=True)
            st.text(st.session_state["pitch"])
            st.download_button("Download pitch ↓",st.session_state["pitch"],"founderlink-pitch.txt",mime="text/plain",type="primary")

st.markdown('<div class="footer"><span>✦ FounderLink <small>by Tarot Coders</small></span><span>BUILT FOR LOCAL IDEAS WITH GLOBAL AMBITION</span></div>',unsafe_allow_html=True)
