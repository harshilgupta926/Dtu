import os
import requests
import streamlit as st

st.set_page_config(page_title="FounderLink", page_icon="🌱", layout="wide")
st.sidebar.title("FounderLink")
st.sidebar.caption("Tarot Coders | Hackathon prototype")
role = st.sidebar.radio("Demo account", ["Founder", "Investor", "Admin"])
page = st.sidebar.radio("Workspace", ["Overview", "Discovery", "Pitch Studio"])
st.sidebar.info("Fictional demo accounts. No real authentication or investment transactions.")
st.title("FounderLink")
st.caption("Connecting local entrepreneurs with relevant investors")
try:
    response = requests.get(os.getenv("FOUNDERLINK_API", "http://127.0.0.1:8000") + "/profiles", timeout=4)
    response.raise_for_status()
    profiles = response.json()
except (requests.RequestException, ValueError):
    st.error("Backend unavailable. Start FastAPI using the README instructions.")
    st.stop()

if page == "Overview":
    st.header(f"{role} dashboard")
    a,b,c = st.columns(3)
    a.metric("Demo founders", sum(p["role"]=="Founder" for p in profiles))
    b.metric("Demo investors", sum(p["role"]=="Investor" for p in profiles))
    c.metric("Sectors", len({p["sector"] for p in profiles}))
    if role == "Admin":
        st.info("Read-only demo overview. Verification and moderation are planned.")
    elif role == "Founder":
        st.info("Explore investors or prepare your business pitch.")
    else:
        st.info("Discover businesses by sector and funding requirements.")
elif page == "Discovery":
    st.header("Discover your next connection")
    sector = st.selectbox("Sector", ["All"] + sorted({p["sector"] for p in profiles}))
    query = st.text_input("Search profiles")
    target = {"Founder":"Investor","Investor":"Founder"}.get(role)
    for p in profiles:
        if target and p["role"] != target:
            continue
        if sector != "All" and p["sector"] != sector:
            continue
        if query.lower() not in " ".join(str(v) for v in p.values()).lower():
            continue
        with st.container(border=True):
            st.subheader(p["name"])
            st.caption(f'{p["role"]} · {p["sector"]} · {p["location"]} · {p["stage"]}')
            st.write(p["description"])
            st.write(f'Demo funding amount: ₹{p["amount"]} lakh')
else:
    st.header("Pitch Studio")
    if role != "Founder":
        st.info("Switch to the founder demo account to prepare a pitch.")
        st.stop()
    st.caption("Manual draft only. AI transcription and generation are planned.")
    with st.form("pitch"):
        name = st.text_input("Business name")
        problem = st.text_area("Problem")
        solution = st.text_area("Solution")
        funding = st.number_input("Funding required (₹ lakh)", min_value=0.0)
        submitted = st.form_submit_button("Preview pitch")
    if submitted:
        if not all(x.strip() for x in (name,problem,solution)):
            st.warning("Complete all text fields.")
        else:
            st.session_state["pitch"] = f"{name}\n\nProblem: {problem}\n\nSolution: {solution}\n\nFunding: ₹{funding:g} lakh"
    if "pitch" in st.session_state:
        st.text(st.session_state["pitch"])
        st.download_button("Download draft", st.session_state["pitch"], "pitch.txt")
