"""Company profiles (type, category, industry), ratings, and peer rankings.

Type and industry come from data/company_profiles.csv, built from the GSCO
intern categorical breakdown. Edit that file to reclassify a company.
"""

import csv
import re
from functools import lru_cache
from pathlib import Path

import pandas as pd

from battlecards import identity, library
from intelligence_ui import STATES, feature_rows

PROFILES = Path(__file__).parent / "data" / "company_profiles.csv"
TYPES = [
    "Data Integration",
    "Modeler",
    "Reporting & Analytics",
    "CRM & Engagement",
    "Audience Data",
    "Consulting & Services",
    "Vertical Solutions",
    "Unclassified",
]
INDUSTRIES = ["General", "Nonprofit", "General & Nonprofit", "Unclassified"]
UNCLASSIFIED = {
    "type": "Unclassified",
    "category": "Unclassified",
    "subcategory": "",
    "industry": "Unclassified",
    "notable_player": "",
    "classification_source": "Not yet classified",
}


@lru_cache(maxsize=1)
def _profiles():
    with PROFILES.open(newline="") as f:
        return {identity(r["company"]): r for r in csv.DictReader(f)}


def profile(name):
    return _profiles().get(identity(name), {**UNCLASSIFIED, "company": name})


def _rating(text):
    m = re.search(r"(\d(?:\.\d+)?)\s*(?:/|out of)\s*5", str(text))
    if m:
        return float(m.group(1))
    try:
        v = float(text)
        return v if 0 < v <= 5 else None
    except (TypeError, ValueError):
        return None


def _review_count(text):
    m = re.search(r"([\d,]+)\+?\s+(?:[A-Za-z0-9-]+\s+){0,2}reviews", str(text), re.I)
    return int(m.group(1).replace(",", "")) if m else None


def ratings(card):
    """G2 and Capterra scores from the battlecard, falling back to the intern sheet."""
    p = profile(card["name"])
    scores = card.get("reviews", {}).get("ratings", {})
    out = {}
    for site, fallback in (("G2", "g2_intern"), ("Capterra", "capterra_intern")):
        value = _rating(scores.get(site, ""))
        out[site] = value if value is not None else _rating(p.get(fallback))
        out[f"{site} reviews"] = _review_count(scores.get(site, ""))
    return out


def canonical_cards(cards=None):
    cards = library() if cards is None else cards
    reviewed = {identity(c["name"]): c for c in cards.values() if c.get("edition")}
    for c in cards.values():
        if c.get("origin") == "Added company" and c.get("features"):
            reviewed.setdefault(identity(c["name"]), c)
    return list(reviewed.values())


def company_table(cards=None, capabilities=None):
    """One row per company: classification, capability counts, ratings.

    When capabilities is given, counts and scores use only those capabilities.
    """
    cards = canonical_cards() if cards is None else cards
    feats = pd.DataFrame(feature_rows(cards))
    if capabilities and len(feats):
        feats = feats[feats["Capability"].isin(capabilities)]
    counts = (
        feats.groupby(["Company", "Status"]).size().unstack(fill_value=0).reindex(columns=STATES, fill_value=0)
        if len(feats)
        else pd.DataFrame(columns=STATES)
    )
    rows = []
    for c in cards:
        p = profile(c["name"])
        n = counts.loc[c["name"]] if c["name"] in counts.index else pd.Series(0, index=STATES)
        assessed = int(n.sum())
        r = ratings(c)
        rows.append(
            {
                "Company": c["name"],
                "Type": p["type"],
                "Category": p["category"],
                "Subcategory": p["subcategory"],
                "Industry": p["industry"],
                "Notable": p.get("notable_player", ""),
                "Supported": int(n["Supported"]),
                "Limited": int(n["Limited"]),
                "Unavailable": int(n["Unavailable"]),
                "Unverified": int(n["Unverified"]),
                "Assessed": assessed,
                "Capability score": (n["Supported"] + 0.5 * n["Limited"]) / assessed if assessed else None,
                "G2": r["G2"],
                "Capterra": r["Capterra"],
                "G2 reviews": r["G2 reviews"],
                "Capterra reviews": r["Capterra reviews"],
                "Classified from": p["classification_source"],
            }
        )
    return pd.DataFrame(rows)


PRIOR_REVIEWS = 10  # Ratings with fewer reviews lean toward the market average.


def adjusted(rating, reviews, average):
    """Bayesian average: a 5.0 from 3 reviews should not beat 4.7 from 400."""
    if pd.isna(rating):
        return None
    n = PRIOR_REVIEWS if pd.isna(reviews) else reviews
    return (n * rating + PRIOR_REVIEWS * average) / (n + PRIOR_REVIEWS)


def rank(table, capability_weight=0.6):
    """Composite score: capability score blended with customer rating.

    Capability score = (Supported + 0.5 x Limited) / assessed capabilities.
    Rating score = mean of review-weighted G2 and Capterra scores, divided by 5.
    A rating with an unknown review count is weighted like 10 reviews.
    Companies with no rating are ranked on capabilities alone and flagged.
    """
    t = table.copy()
    t["Rating"] = t[["G2", "Capterra"]].mean(axis=1, skipna=True)
    for site in ("G2", "Capterra"):
        avg = t[site].mean()
        t[f"{site} adj"] = t.apply(lambda r: adjusted(r[site], r[f"{site} reviews"], avg), axis=1)
    t["Weighted rating"] = t[["G2 adj", "Capterra adj"]].astype(float).mean(axis=1, skipna=True)
    t["Reviews"] = t[["G2 reviews", "Capterra reviews"]].sum(axis=1, min_count=1).astype("Int64")
    t["Rating score"] = t["Weighted rating"] / 5
    w = capability_weight
    t["Composite"] = t.apply(
        lambda r: (
            w * r["Capability score"] + (1 - w) * r["Rating score"]
            if pd.notna(r["Rating score"]) and pd.notna(r["Capability score"])
            else r["Capability score"]
        ),
        axis=1,
    )
    t["Basis"] = t["Rating score"].map(lambda v: "Capabilities + ratings" if pd.notna(v) else "Capabilities only")
    t = t.sort_values(["Composite", "Supported", "Rating"], ascending=False, na_position="last")
    t["Rank"] = range(1, len(t) + 1)
    t["Rank in type"] = t.groupby("Type")["Composite"].rank(ascending=False, method="min").astype("Int64")
    return t
