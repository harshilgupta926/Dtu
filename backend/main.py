from fastapi import FastAPI

app = FastAPI(title="FounderLink Demo")
PROFILES = [
    {"name":"GreenRoots","role":"Founder","sector":"Agriculture","location":"Jaipur","stage":"Seed","amount":25,"description":"Affordable irrigation for small farms."},
    {"name":"CraftBridge","role":"Founder","sector":"Retail","location":"Kolkata","stage":"Early","amount":15,"description":"Digital marketplace for local artisans."},
    {"name":"Demo Impact Ventures","role":"Investor","sector":"Agriculture","location":"Jaipur","stage":"Seed","amount":30,"description":"Supports sustainable rural businesses."},
    {"name":"Demo Local Capital","role":"Investor","sector":"Retail","location":"Kolkata","stage":"Early","amount":20,"description":"Supports regional commerce."},
]

@app.get("/health")
def health():
    return {"status":"ok","mode":"demo"}

@app.get("/profiles")
def profiles():
    return PROFILES
