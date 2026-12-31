"""Two-sided explainable fit, independent of any investment recommendation."""
STAGES = ("Seed", "Early", "Growth")
REMOTE = {"remote", "anywhere", "remote-friendly"}


def normalized(value):
    return " ".join(value.casefold().split())


def rank_matches(profile, candidates):
    results = []
    for other in candidates:
        if other["role"] == profile["role"] or other["id"] == profile["id"] or other["status"] != "approved":
            continue
        founder, investor = (profile, other) if profile["role"] == "Founder" else (other, profile)
        industry = 40 if normalized(founder["sector"]) == normalized(investor["sector"]) else 0
        distance = abs(STAGES.index(founder["stage"]) - STAGES.index(investor["stage"]))
        stage = (35, 17.5, 0)[distance]
        place = normalized(investor["location"])
        location = 12.5 if place in REMOTE else 25 if place == normalized(founder["location"]) else 0
        min_ticket = float(investor.get("minimum_amount", 0))
        max_ticket = float(investor["amount"])
        ask = float(founder["amount"])
        compatible = min_ticket <= ask <= max_ticket
        if compatible:
            funding_gap = 0.0
            funding_note = f"Ask ₹{ask:g}L is within ₹{min_ticket:g}L–₹{max_ticket:g}L"
        elif ask > max_ticket:
            funding_gap = round(ask - max_ticket, 2)
            funding_note = f"Ask is ₹{funding_gap:g}L above max ticket (₹{max_ticket:g}L)"
        else:
            funding_gap = round(min_ticket - ask, 2)
            funding_note = f"Ask is ₹{funding_gap:g}L below min ticket (₹{min_ticket:g}L)"
        results.append({
            "profile": other, "score": industry + stage + location, "funding_compatible": compatible,
            "funding_gap": funding_gap, "funding_note": funding_note,
            "reasons": [f"Industry {industry}/40", f"Stage {stage}/35", f"Location {location}/25"],
        })
    return sorted(results, key=lambda r: (not r["funding_compatible"], -r["score"], r["profile"]["name"].casefold(), r["profile"]["id"]))
