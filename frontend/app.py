"""FounderLink Phase 1: premium Streamlit demo UI."""
from __future__ import annotations

import html
import os
from pathlib import Path
import requests
import streamlit as st

st.set_page_config(page_title="FounderLink · Where ideas meet opportunity", page_icon="✦", layout="wide")
st.markdown("<style>" + (Path(__file__).parent / "styles.css").read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)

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
    <div class="profile-foot"><div><small>STAGE</small><b>{stage}</b></div><div><small>DEMO FUNDING</small><b>₹{amount} lakh</b></div></div>
    </article>"""

with st.sidebar:
    st.markdown('<div class="brand"><div class="mark">✦</div><div><strong>Founder<span>Link</span></strong><small>TAROT CODERS / DEMO WORKSPACE</small></div></div>', unsafe_allow_html=True)
    st.markdown('<div class="sidebar-heading">EXPERIENCE AS</div>', unsafe_allow_html=True)
    role = st.selectbox("Demo role", ["Founder", "Investor", "Admin"], label_visibility="collapsed")
    st.markdown('<div class="sidebar-heading">WORKSPACE</div>', unsafe_allow_html=True)
    if "page" not in st.session_state:
        st.session_state.page = "Overview"
    for route, title in [("Overview", "◫  Overview"), ("Discovery", "⌕  Discovery"), ("Pitch Studio", "✎  Pitch Studio")]:
        st.button(title, key="nav_"+route, type="primary" if st.session_state.page == route else "secondary", use_container_width=True, on_click=select_page, args=(route,))
    st.markdown('<div class="sidebar-note"><i class="pulse"></i> DEMO ENVIRONMENT<small>Fictional accounts and sample profiles. No actual verification or investment transactions.</small></div>', unsafe_allow_html=True)

if not st.session_state.get("founderlink_splash_seen"):
    st.markdown('<div class="splash" aria-hidden="true"><div class="splash-inner"><div class="splash-symbol">✦</div><div class="splash-name">FounderLink</div><div class="splash-caption">WHERE IDEAS MEET OPPORTUNITY</div><div class="splash-track"><span></span></div></div></div>', unsafe_allow_html=True)
    st.session_state.founderlink_splash_seen = True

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

if st.session_state.page == "Overview":
    st.markdown("""<section class="hero"><div class="hero-copy"><div class="hero-kicker"><i class="pulse"></i> INDIA'S NEXT GENERATION OF IDEAS</div>
    <h1>Big ideas deserve<br><em>the right connections.</em></h1>
    <p>From emerging founders to aligned investors. Discover people, shape your pitch, and take the first step toward what comes next.</p>
    <div class="hero-steps"><span>01 / DISCOVER</span><span>02 / PITCH</span><span>03 / CONNECT</span></div></div>
    <div class="hero-art" aria-hidden="true"><div class="ring ring-one"></div><div class="ring ring-two"></div><div class="core">✦</div><span class="satellite satellite-one">F</span><span class="satellite satellite-two">I</span></div></section>""", unsafe_allow_html=True)
    metrics = [("DEMO FOUNDERS",len(founders),"Businesses in this prototype"),("DEMO INVESTORS",len(investors),"Potential connections"),("MARKET SECTORS",len(sectors),"Represented in profiles")]
    st.markdown('<div class="metrics">'+"".join(f'<div class="metric-card"><small>{esc(label)}</small><strong>{n:02d}</strong><p>{esc(note)}</p></div>' for label,n,note in metrics)+'</div>',unsafe_allow_html=True)
    st.markdown(f'<div class="section-heading"><span>YOUR WORKSPACE</span><h2>Welcome, {esc(role)}</h2><p>A focused place to explore your next opportunity.</p></div>',unsafe_allow_html=True)
    if role == "Founder":
        st.markdown('<div class="feature-grid"><article class="feature"><div class="feature-icon">⌕</div><h3>Find the right investor</h3><p>Browse investors by sector, location and interests.</p><small>EXPLORE OPPORTUNITIES →</small></article><article class="feature"><div class="feature-icon">✎</div><h3>Make your pitch count</h3><p>Craft and download a structured business pitch.</p><small>START BUILDING →</small></article></div>',unsafe_allow_html=True)
        left,right = st.columns(2)
        with left:
            if st.button("Explore investors →",type="primary",use_container_width=True): navigate("Discovery")
        with right:
            if st.button("Create a pitch →",use_container_width=True): navigate("Pitch Studio")
    elif role == "Investor":
        st.markdown('<div class="feature-grid"><article class="feature"><div class="feature-icon">◇</div><h3>Find promising founders</h3><p>Explore emerging businesses and founder stories.</p><small>DISCOVER FOUNDERS →</small></article><article class="feature"><div class="feature-icon">◎</div><h3>Explore by sector</h3><p>Filter opportunities by your interests.</p><small>FILTER THE DISCOVERY →</small></article></div>',unsafe_allow_html=True)
        if st.button("Explore founders →",type="primary"): navigate("Discovery")
    else:
        st.info("Read-only admin preview. Verification, moderation and analytics are planned for later phases.")
    st.markdown('<div class="workflow"><span>HOW IT WORKS</span><div><b>01</b> Share your vision</div><div><b>02</b> Discover aligned people</div><div><b>03</b> Build relationships</div></div>',unsafe_allow_html=True)

elif st.session_state.page == "Discovery":
    st.markdown('<div class="section-heading"><span>EXPLORE / PEOPLE</span><h2>Discover your next connection</h2><p>Real relationships begin with aligned interests. All profiles shown are fictional.</p></div>',unsafe_allow_html=True)
    c1,c2 = st.columns([1,2])
    with c1: sector = st.selectbox("Sector",["All sectors"]+sectors)
    with c2: query = st.text_input("Search profiles",placeholder="Name, city, sector or idea…")
    target = {"Founder":"Investor","Investor":"Founder"}.get(role)
    visible = [p for p in profiles if (not target or p.get("role")==target) and (sector=="All sectors" or p.get("sector")==sector) and query.casefold() in " ".join(map(str,p.values())).casefold()]
    st.markdown(f'<div class="result-label">SHOWING {len(visible)} DEMO PROFILE(S)</div>',unsafe_allow_html=True)
    if not visible: st.info("No matching profiles. Try another sector or search term.")
    for i in range(0,len(visible),2):
        cols = st.columns(2)
        for col,p in zip(cols,visible[i:i+2]):
            with col: st.markdown(profile_card(p),unsafe_allow_html=True)
    st.caption("Demo discovery only. Actual messaging and AI match scores are not implemented yet.")

else:
    st.markdown('<div class="section-heading"><span>CREATE / PITCH STUDIO</span><h2>Turn your vision into a pitch</h2><p>Structure your business idea. Voice input and AI assistance are planned for Phase 2.</p></div>',unsafe_allow_html=True)
    if role != "Founder":
        st.info("Select the Founder demo role in the sidebar to create a pitch.")
        st.stop()
    st.markdown('<div class="steps"><span class="active">01 · YOUR IDEA</span><span>02 · PREVIEW</span><span>03 · DOWNLOAD</span></div>',unsafe_allow_html=True)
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
    st.markdown('<div class="coming"><strong>COMING NEXT · AI PITCH STUDIO</strong><p>Multilingual speech transcription, AI pitch writing, and investor matching are not active in Phase 1.</p></div>',unsafe_allow_html=True)

st.markdown('<div class="footer"><span>✦ FounderLink <small>by Tarot Coders</small></span><span>BUILT FOR LOCAL IDEAS WITH GLOBAL AMBITION</span></div>',unsafe_allow_html=True)
