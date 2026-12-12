"""Import battlecards in the GSCO (November 2026) template and enrich older cards.

Usage:
    python tools/import_gsco_battlecards.py data/battlecards.json CARD.docx [CARD.docx ...]
    python tools/import_gsco_battlecards.py data/battlecards.json --enrich-only

Sections are found by their headings, so table order and count can vary.
A card that replaces an existing one is archived in data/battlecard_editions.json
first, so earlier editions stay available for trend tracking.

Older (July 2026) cards lack the newer sections. For those, sections that can be
built from facts already in the card are derived and labelled with their source;
sections that need outside research are left empty for the next GSCO refresh.
"""

import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
EDITION = "November 2026 (GSCO)"
DERIVED = "Derived from the July 2026 battlecard"
PRICE_PARAMS = ("Pricing Model", "Structure", "Public Pricing", "Predictability")
SUITE = re.compile(r"\n?\s*((?:iPaaS)?\s*(?:M?DI)?)\s*$")


def paragraphs(element):
    return [
        v
        for p in element.iter(W + "p")
        if (v := "".join(t.text or "" for t in p.iter(W + "t")).strip())
    ]


def rows(table):
    return [
        ["\n".join(paragraphs(c)) for c in r.findall(W + "tc")]
        for r in table.findall(W + "tr")
    ]


def normalized(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def split_title(text):
    """'Title\\nbody' -> (title without numbering or ticks, body)."""
    title, _, body = text.partition("\n")
    return re.sub(r"^(?:\d+\.?|✓)\s*", "", title).strip(), body.strip()


def sections(path):
    body = ET.fromstring(ZipFile(path).read("word/document.xml")).find(W + "body")
    found = {}
    for t in body.findall(W + "tbl"):
        r = rows(t)
        if not r or not r[0]:
            continue
        first = r[0][0].split("\n")[0].strip()
        for key, pattern in (
            ("header", r"^How MADTECH\.AI Wins"),
            ("quadrant", r"^Value vs\. Completeness"),
            ("insight", r"^Battlecard Insight"),
            ("ratings", r"Ratings$"),
            ("customers", r"^Customer Insights"),
            ("features", r"^Feature/Capability Comparison"),
            ("pricing", r"^Pricing$"),
            ("apart", r"^What Sets MADTECH\.AI Apart"),
            ("opportunities", r"^Business Intelligence Opportunities"),
            ("implications", r"^Implications"),
            ("architecture", r"^Technical Architecture"),
            ("citations", r"^Citations$"),
        ):
            if key not in found and re.search(pattern, first):
                found[key] = t
                break
    return found


def parse_ratings(table):
    text = paragraphs(table)
    scores = {}
    for site in ("G2", "Capterra"):
        if site in text:
            i = text.index(site)
            excerpt = text[i + 1 : i + 3]
            if excerpt and re.match(r"^[0-5](?:\.\d+)?\s*/\s*5", excerpt[0]):
                scores[site] = " ".join(s for s in excerpt if s not in ("G2", "Capterra"))
    note = next((v.lstrip("⚠ ") for v in text if v.startswith("⚠")), "")
    return scores, note


def parse_customers(table):
    text = " ".join(paragraphs(table))
    segments = {
        label: int(pct)
        for label, pct in re.findall(r"(Small-Business|Mid-Market|Enterprise)\s+(\d+)%", text)
    }
    said = re.search(r"What Reviewers Say:\s*(.+)$", text)
    basis = re.search(r"Reviewer Company Size \(([^)]+)\)", text)
    return {
        "segments": segments,
        "segment_source": basis.group(1) if basis else "",
        "summary": said.group(1).strip() if said else "",
        "source": EDITION,
    }


def parse_features(table):
    features, suites = [], {}
    for r in rows(table)[2:]:
        if len(r) != 3:
            continue
        label, them, us = r
        m = SUITE.search(us)
        tag = m.group(1).strip() if m else ""
        if tag:
            us = us[: m.start()].strip()
            suites[label] = ["MDI" if t in ("MDI", "DI") else t for t in tag.split()]
        features.append([label, them, us])
    return features, suites


def parse_pricing(table, name):
    pricing, swot, challenges, value = [], {}, [], []
    for r in rows(table):
        if len(r) == 3 and r[0] in PRICE_PARAMS:
            pricing.append(r)
        for cell in r:
            head = cell.split("\n")[0].strip().upper()
            if head in ("STRENGTHS", "WEAKNESSES", "OPPORTUNITIES", "THREATS"):
                swot[head.lower()] = [
                    b.lstrip("•").strip() for b in cell.split("\n")[1:] if b.strip("• ")
                ]
        if len(r) == 2 and re.match(r"^\d\s", r[0]):
            challenges.append(r[0])
            value.append(r[1])
    if swot:
        swot["source"] = EDITION
        swot["perspective"] = f"MADTECH.AI against {name}"
    return pricing, swot, challenges, value


def parse_opportunities(table):
    items, current = [], None
    for r in rows(table)[1:]:
        cells = [c for c in r if c.strip()]
        if not cells:
            continue
        roi = next((c for c in cells if re.search(r"\bROI\b", c)), None)
        if roi and re.match(r"^\d+\.", cells[0]):
            current = {"title": split_title(cells[0])[0], "roi": roi.replace("ROI", "").strip().title(), "detail": ""}
            items.append(current)
        elif current is not None:
            current["detail"] = (current["detail"] + " " + " ".join(cells)).strip()
    return items


def parse_implications(table):
    out = []
    for r in rows(table)[2:]:
        cells = [c for c in r if c.strip()]
        if len(cells) >= 2:
            (imp, imp_text), (step, step_text) = split_title(cells[0]), split_title(cells[-1])
            out.append({"implication": imp, "detail": imp_text, "next_step": step, "step_detail": step_text})
    return out


def parse_citations(table):
    claims, refs, in_sources = [], [], False
    for r in rows(table)[1:]:
        text = " ".join(r).strip()
        if text.startswith("Source Details"):
            in_sources = True
            continue
        if not in_sources and len(r) == 2 and r[0] != "Claim / Section":
            claims.append({"claim": r[0], "refs": r[1]})
        elif in_sources and re.match(r"^\[\d+\]", text):
            m = re.search(r"https?://[^\s|<>]+", text)
            if m:
                label = " ".join(text[: m.start()].replace("URL:", "").split()).strip(" /")
                refs.append({"label": label, "url": m.group(0).rstrip(".,;)")})
    return claims, refs


def import_card(path):
    s = sections(path)
    header = paragraphs(s["header"])
    name = header[1]
    quad = rows(s["quadrant"])[0]
    overview = quad[-1].split("\n")[1:]
    labels = quad[0].split("\n")
    # Quadrant labels read "●, <product>, <category>" for each plotted product.
    category = ""
    for i, v in enumerate(labels[:-2]):
        if v == "●" and labels[i + 1] != "MADTECH.AI":
            category = labels[i + 2]
            break
    insight = paragraphs(s["insight"])[1:2]
    scores, note = parse_ratings(s["ratings"])
    features, suites = parse_features(s["features"])
    pricing, swot, challenges, value = parse_pricing(s["pricing"], name)
    apart = rows(s["apart"])
    difference = [v for r in apart[1:4] for v in r if v]
    testimonials = [v for r in apart[4:5] for v in r if v and "client" in v.lower()]
    claims, refs = parse_citations(s["citations"]) if "citations" in s else ([], [])
    arch = [r for r in rows(s["architecture"])[2:] if len(r) == 3]
    card = dict(
        name=name,
        headline=category or "Competitive product profile",
        overview="\n\n".join(overview),
        insight=insight[0] if insight else "",
        features=features,
        pricing=pricing,
        architecture=arch,
        challenges=challenges,
        value=value,
        difference=difference,
        reviews={
            "ratings": scores,
            "period": f"Reported in the {EDITION} edition",
            "note": note,
        },
        source=Path(path).name,
        origin="Supplied battlecard",
        edition=EDITION,
        citations=refs,
        claims=claims,
        feature_suites=suites,
        swot=swot,
        opportunities=parse_opportunities(s["opportunities"]) if "opportunities" in s else [],
        implications=parse_implications(s["implications"]) if "implications" in s else [],
    )
    if "customers" in s:
        card["customers"] = parse_customers(s["customers"])
    if testimonials:
        card["testimonials"] = testimonials
    for key in ("features", "architecture", "pricing", "challenges"):
        assert card[key], f"{name}: no {key} parsed"
    return card


# ---------- enrichment for cards in the older template ----------

def status(text):
    t = text.strip()
    return "yes" if t.startswith("✓") else "partial" if t.startswith("!") else "no" if t.startswith("✗") else "unknown"


def overview_field(overview, label):
    m = re.search(label + r":\s*(.+?)(?:\n|$)", overview)
    return m.group(1).strip() if m else ""


def enrich(card, suites):
    """Fill newer sections from facts already in an older card."""
    name = card["name"]
    if suites and not card.get("feature_suites"):
        card["feature_suites"] = {f[0]: suites[f[0]] for f in card["features"] if f[0] in suites}
    if not card.get("customers"):
        target = overview_field(card["overview"], "Who They Target")
        access = overview_field(card["overview"], "Data They Access")
        card["customers"] = {
            "segments": {},
            "segment_source": "",
            "summary": target,
            "data_access": access,
            "source": DERIVED if (target or access) else "",
        }
    if not card.get("swot"):
        missing = [f[0] for f in card["features"] if status(f[1]) == "no"]
        partial = [f[0] for f in card["features"] if status(f[1]) == "partial"]
        matched = [f[0] for f in card["features"] if status(f[1]) == "yes"]
        strengths = [f"{cap}: included in MADTECH.AI; {name} does not offer it" for cap in missing[:4]]
        if partial:
            strengths.append(f"Fuller coverage where {name} is limited: " + ", ".join(partial[:4]))
        weaknesses = [f"{name} also supports " + ", ".join(matched[:6])] if matched else []
        ratings = card.get("reviews", {}).get("ratings", {})
        threats = [
            f"{name} is well rated on {site} ({text})"
            for site, text in ratings.items()
            if re.match(r"^(4\.[5-9]|5)", text)
        ]
        if len(matched) >= 8:
            threats.append(f"{name} covers {len(matched)} of {len(card['features'])} compared capabilities")
        opportunities = [split_title(c)[0] + f" ({name})" for c in card.get("challenges", [])]
        card["swot"] = {
            "strengths": strengths,
            "weaknesses": weaknesses,
            "opportunities": opportunities,
            "threats": threats,
            "perspective": f"MADTECH.AI against {name}",
            "source": DERIVED + " (capability comparison and challenges)",
        }
    if not card.get("implications"):
        pairs = zip(card.get("challenges", []), card.get("value", []))
        card["implications"] = [
            {
                "implication": split_title(c)[0],
                "detail": split_title(c)[1],
                "next_step": split_title(v)[0],
                "step_detail": split_title(v)[1],
            }
            for c, v in pairs
        ]
        card["implications_source"] = DERIVED + " (challenge and win pairs)"
    card.setdefault("opportunities", [])
    return card


def main():
    target = Path(sys.argv[1])
    cards = json.loads(target.read_text())
    paths = [p for p in sys.argv[2:] if p != "--enrich-only"]
    editions_path = target.with_name("battlecard_editions.json")
    editions = json.loads(editions_path.read_text()) if editions_path.exists() else []
    index = {normalized(c["name"]): i for i, c in enumerate(cards)}
    for path in paths:
        card = import_card(path)
        key = normalized(card["name"])
        if key in index:
            old = cards[index[key]]
            if old.get("edition") != card["edition"]:
                editions.append(old)
            if old.get("earlier_voice"):
                card["earlier_voice"] = old["earlier_voice"]
            if card["headline"] == "Competitive product profile" and old.get("headline"):
                card["headline"] = old["headline"]
            cards[index[key]] = card
            print("updated", card["name"])
        else:
            index[key] = len(cards)
            cards.append(card)
            print("added", card["name"])
    suites = {}
    for c in cards:
        if c.get("edition") == EDITION:
            suites.update(c.get("feature_suites", {}))
    for c in cards:
        if c.get("edition") != EDITION:
            enrich(c, suites)
    cards.sort(key=lambda c: c["name"].casefold())
    target.write_text(json.dumps(cards, indent=1, ensure_ascii=False) + "\n")
    if editions:
        editions_path.write_text(json.dumps(editions, indent=1, ensure_ascii=False) + "\n")
    print(len(cards), "cards;", len(editions), "archived editions")


if __name__ == "__main__":
    main()
