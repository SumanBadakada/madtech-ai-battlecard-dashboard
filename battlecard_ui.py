"""Browse, research, and contribute competitive battlecards in Streamlit."""

from datetime import date
from html import escape
import json
import streamlit as st

from market_ui import discovery_queue
from product_monitor import feeds
from peers_ui import classification_chips
from viz import legend, segmented_rows
from profiles import canonical_cards

from battlecards import (
    card_label,
    directory_entries,
    draft_from_directory,
    identity,
    library,
    matching,
    save_card,
    supplied,
    valid_link,
    wikipedia,
)

PRICES = ["Pricing model", "Structure", "Public pricing", "Predictability"]


@st.cache_data(ttl=86400, show_spinner=False)
def directory(provider):
    return directory_entries(provider)


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def lookup(query):
    matches, unavailable = [], []
    for provider in ("Integration directory", "YC directory", "Wikipedia"):
        try:
            results = (
                wikipedia(query)
                if provider == "Wikipedia"
                else matching(directory(provider), query)
            )
            matches.extend(
                (name, detail, url, provider)
                for name, detail, url in results
                if valid_link(url)
            )
        except (OSError, ValueError, KeyError):
            unavailable.append(provider)
    return matches, unavailable


def comparison(rows, company, column, tags=None):
    if not rows:
        st.caption("No comparison recorded.")
        return

    def cell(value):
        return (
            escape(value)
            if value.strip()
            else '<span class="bc-missing">Not provided</span>'
        )

    header = "".join(
        f'<th scope="col">{escape(h)}</th>' for h in (column, company, "MADTECH.AI")
    )
    def label(k):
        chips = "".join(f'<span class="bc-suite">{escape(t)}</span>' for t in (tags or {}).get(k, []))
        return cell(k) + (f'<div class="bc-suites">{chips}</div>' if chips else "")

    body = "".join(
        f'<tr><th scope="row">{label(k)}</th><td>{cell(a)}</td><td>{cell(b)}</td></tr>'
        for k, a, b in rows
    )
    st.html(
        f'<div class="bc-table" tabindex="0" aria-label="{column} comparison"><table><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></div>'
    )


def points(heading, items):
    if items:
        entries = "".join(f"<li>{escape(item)}</li>" for item in items if item)
        st.html(
            f'<section class="bc-notes"><h3>{escape(heading)}</h3><ul>{entries}</ul></section>'
        )


def comparison_editor(label, rows, cols):
    data = [dict(zip(cols, row)) for row in rows]
    edited = st.data_editor(
        data,
        column_order=cols,
        column_config={k: st.column_config.TextColumn(k, max_chars=1200) for k in cols},
        num_rows="dynamic",
        hide_index=True,
        key=label,
        width="stretch",
    )
    return [
        [str(row.get(k) or "").strip() for k in cols]
        for row in edited
        if str(row.get(cols[0]) or "").strip() and any(row.get(k) for k in cols[1:])
    ]


@st.dialog("Company battlecard", width="large")
def editor(initial, gate, previous=None):
    gate()
    st.caption("Saved cards are visible to other workspace visitors.")
    with st.form("company_card_editor"):
        a, b = st.columns(2)
        name = a.text_input(
            "Company name",
            value=initial.get("name", ""),
            max_chars=100,
            disabled=bool(initial.get("name")),
        )
        source = b.text_input(
            "Source URL", value=initial.get("source", ""), max_chars=1000
        )
        overview = st.text_area(
            "Company overview", value=initial.get("overview", ""), max_chars=4000
        )
        headline = st.text_input(
            "Positioning against MADTECH.AI",
            value=initial.get("headline", ""),
            max_chars=500,
        )
        with st.expander("Capabilities and pricing", expanded=previous is None):
            st.caption("Enter one comparison per row. Leave unknown values blank.")
            features = comparison_editor(
                "Feature inputs",
                initial.get("features") or [["", "", ""]],
                ["Capability", "Company", "MADTECH.AI"],
            )
            pricing = comparison_editor(
                "Pricing inputs",
                initial.get("pricing") or [[k, "", ""] for k in PRICES],
                ["Parameter", "Company", "MADTECH.AI"],
            )
        with st.expander("Sales notes and customer feedback"):
            notes = {}
            for key, title in (
                ("challenges", "Competitor challenges"),
                ("difference", "MADTECH.AI differentiators"),
                ("value", "Pricing advantages"),
            ):
                notes[key] = st.text_area(
                    title, value="\n".join(initial.get(key, [])), max_chars=4000
                ).splitlines()
            reviews = initial.get("reviews", {})
            ratings = {}
            for site, col in zip(("G2", "Capterra"), st.columns(2)):
                old = reviews.get("ratings", {}).get(site)
                score = col.number_input(
                    f"{site} score out of 5",
                    min_value=0.0,
                    max_value=5.0,
                    step=0.1,
                    value=float(old) if old else None,
                )
                if score is not None:
                    ratings[site] = str(score)
            period = st.text_input(
                "Review period or checked date",
                value=reviews.get("period", ""),
                max_chars=100,
            )
            likes = st.text_area(
                "What customers like",
                value="\n".join(reviews.get("likes", [])),
                max_chars=4000,
            ).splitlines()
            concerns = st.text_area(
                "Customer concerns",
                value="\n".join(reviews.get("concerns", [])),
                max_chars=4000,
            ).splitlines()
        save = st.form_submit_button("Save battlecard", type="primary")
    if save:
        if not name.strip() or not overview.strip() or not valid_link(source.strip()):
            st.error(
                "Enter a company name, an overview, and an HTTP or HTTPS source URL."
            )
            return
        card = dict(
            name=name.strip(),
            overview=overview.strip(),
            headline=headline.strip(),
            source=source.strip(),
            origin="Added company",
            updated=str(date.today()),
            evidence=initial.get("evidence", {}),
            features=features,
            pricing=pricing,
            reviews=dict(
                likes=likes, concerns=concerns, ratings=ratings, period=period
            ),
            **notes,
        )
        try:
            save_card(card, previous)
        except ValueError as exc:
            st.error(str(exc))
            return
        key = identity(name)
        st.session_state.open_company = "analyst:" + key if key in supplied() else key
        st.rerun()


def company_search(cards, gate):
    candidate = discovery_queue(cards)
    if candidate:
        editor(draft_from_directory(candidate["name"], candidate["description"], candidate["url"]), gate)
    st.subheader("Find a company")
    with st.form("search_companies"):
        query = st.text_input(
            "Company or product name", placeholder="e.g. Fivetran", max_chars=100
        )
        search = st.form_submit_button("Search directories", type="primary")
    if search and not query.strip():
        st.session_state.pop("company_hits", None)
        st.info("Enter a company name to search.")
    if search and query.strip():
        with st.spinner("Searching public company directories…"):
            st.session_state.company_hits = lookup(query.strip())
    if "company_hits" in st.session_state:
        hits, failed = st.session_state.company_hits
        if failed:
            st.caption("Unavailable sources · " + ", ".join(failed))
        if hits:
            selected = st.selectbox(
                "Directory matches",
                range(len(hits)),
                format_func=lambda i: f"{hits[i][0]} · {hits[i][3]}",
            )
            name, description, url, provider = hits[selected]
            st.text(description)
            st.link_button(f"Open {provider} source", url)
            if identity(name) in cards:
                if st.button("View existing battlecard"):
                    st.session_state.open_company = identity(name)
                    st.rerun()
            elif st.button("Add this company", type="primary"):
                with st.spinner("Checking available vendor documentation…"):
                    draft = draft_from_directory(name, description, url)
                editor(draft, gate)
        else:
            st.info("No matches returned. You can add a company using a source URL.")
    if st.button("Add a company manually"):
        editor({}, gate)


def open_search():
    st.session_state.goto_discovery = True


def positioning_map(card):
    if "map" not in card:
        return ""
    points = []
    legend = []
    for name, (speed, completeness) in card["map"].items():
        style = "mdi" if name == "MADTECH.AI" else "vendor"
        points.append(
            f'<i class="bc-dot {style}" style="left:{speed}%;bottom:{completeness}%"></i>'
        )
        legend.append(f'<span class="{style}">{escape(name)}</span>')
    return f"""<figure class="bc-map" aria-label="Qualitative positioning from the supplied card">
        <div class="bc-axis">Completeness ↑</div><div class="bc-plot">{"".join(points)}</div>
        <div class="bc-axis right">Speed to value →</div>
        <figcaption>{"".join(legend)}</figcaption></figure>"""


def provenance(text):
    """Small note saying where a section's content came from."""
    if text:
        st.caption(f"Source: {text}")


def swot_grid(swot, name):
    boxes = [
        ("strengths", "Strengths", "MADTECH.AI advantages"),
        ("weaknesses", "Weaknesses", f"Where {name} holds its own"),
        ("opportunities", "Opportunities", "Openings to pursue"),
        ("threats", "Threats", "Risks to watch"),
    ]
    cells = []
    for key, title, sub in boxes:
        items = swot.get(key) or []
        body = (
            "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>"
            if items
            else '<p class="bc-missing">None identified in this card.</p>'
        )
        cells.append(f'<div class="bc-swot-cell {key}"><h4>{title}</h4><small>{escape(sub)}</small>{body}</div>')
    st.html(f'<div class="bc-swot">{"".join(cells)}</div>')


def strategy(card):
    name = card["name"]
    swot = card.get("swot") or {}
    st.subheader("SWOT analysis")
    if swot:
        st.caption(swot.get("perspective", ""))
        swot_grid(swot, name)
        provenance(swot.get("source"))
    else:
        st.caption("No SWOT recorded for this card.")

    st.subheader("Business intelligence opportunities")
    opps = card.get("opportunities") or []
    if opps:
        st.caption("Ranked opportunities to expand MADTECH.AI's capabilities, highest ROI first.")
        st.html(
            '<div class="bc-opps">'
            + "".join(
                f'<div class="bc-opp"><div class="bc-opp-head"><b>{i}. {escape(o["title"])}</b>'
                f'<span class="bc-roi {escape(o.get("roi", "").lower())}">{escape(o.get("roi", ""))} ROI</span></div>'
                f'<p>{escape(o.get("detail", ""))}</p></div>'
                for i, o in enumerate(opps, 1)
            )
            + "</div>"
        )
        provenance(card.get("edition"))
    else:
        st.info(
            "Not yet researched for this card. Business intelligence opportunities come from GSCO research "
            "and will be added when this company is refreshed in the newer battlecard template."
        )

    st.subheader(f"Implications & possible next steps")
    imps = card.get("implications") or []
    if imps:
        st.html(
            '<div class="bc-table"><table class="bc-imp"><thead><tr><th>Implication for MADTECH.AI</th>'
            '<th>Possible next step</th></tr></thead><tbody>'
            + "".join(
                f'<tr><td><b>{escape(x["implication"])}</b><br>{escape(x.get("detail", ""))}</td>'
                f'<td><b>{escape(x["next_step"])}</b><br>{escape(x.get("step_detail", ""))}</td></tr>'
                for x in imps
            )
            + "</tbody></table></div>"
        )
        provenance(card.get("implications_source") or card.get("edition"))
    else:
        st.caption("No implications recorded for this card.")


def customer_insights(card):
    info = card.get("customers") or {}
    st.subheader("Customer insights")
    if not any(info.get(k) for k in ("segments", "summary", "data_access")):
        st.caption("No customer information recorded for this card.")
        return
    segments = info.get("segments") or {}
    if segments:
        keys = ["Small-Business", "Mid-Market", "Enterprise"]
        colors = dict(zip(keys, ["#8EC5FF", "#2471F8", "#192C58"]))
        st.caption(f"Reviewer company size ({info.get('segment_source') or 'G2'})")
        st.html(
            legend([(k, colors[k]) for k in keys])
            + segmented_rows(
                [{"label": card["name"], "counts": segments,
                  "right": " · ".join(f"{segments.get(k, 0)}%" for k in keys)}],
                keys, colors, 100, "% of reviewers"
            )
        )
    else:
        st.caption("Reviewer company-size split: not yet researched for this card.")
    if info.get("summary"):
        points("Who they serve" if not segments else "What reviewers say", [info["summary"]])
    if info.get("data_access"):
        points("Data they access", [info["data_access"]])
    provenance(info.get("source"))


def battlecards(gate, view, peers_page=None):
    cards = library()
    if view == "Find and add companies":
        company_search(cards, gate)
        return
    search, action = st.columns([3, 1], vertical_alignment="bottom")
    selected = search.selectbox(
        "Company battlecard", sorted(cards, key=lambda k: card_label(cards, k).casefold()),
        format_func=lambda k: card_label(cards, k), key="card_selection",
    )
    action.button("Find new companies", icon=":material/search:", on_click=open_search, width="stretch")
    card = cards[selected]
    name = card["name"]
    added = card["origin"] == "Added company"
    st.html(
        f"""<section class="bc-cover"><div><div class="sd-label">Competitive battlecard</div>
    <h1>{escape(name)} <span>vs</span> <em>MADTECH.AI</em></h1>
    <p>{escape(card["headline"] or card["overview"])}</p>{classification_chips(name)}</div>{positioning_map(card)}</section>"""
    )
    if added:
        st.caption(f"Analyst entry · Updated {card['updated']}")
        st.link_button("Open company source", card["source"])
    else:
        st.caption(
            f"Source: {card['source']} · Pricing, ratings and competitive claims reflect the supplied card."
        )
    if card in canonical_cards(cards) and st.button("Compare this company", icon=":material/compare_arrows:"):
        st.session_state.compare_company = name
        st.switch_page(peers_page)
    overview, plan, features, price, reviews, references = st.tabs(
        ["Brief", "Strategy", "Product", "Pricing", "Customers & reviews", "Sources"]
    )
    with plan:
        strategy(card)
    with overview:
        if card["overview"]:
            st.subheader("Company overview")
            for paragraph in card["overview"].split("\n\n"):
                st.markdown(escape(paragraph), unsafe_allow_html=False)
        if card.get("insight"):
            st.info(card["insight"])
        a, b = st.columns(2)
        with a:
            points("Competitor challenges", card["challenges"])
        with b:
            points("MADTECH.AI differentiators", card["difference"])
        if card.get("testimonials"):
            with st.expander("MADTECH.AI customer testimonials"):
                for quote in card["testimonials"]:
                    st.text(quote)
    with features:
        section = (
            st.radio(
                "Product comparison",
                ["Capabilities", "Architecture"],
                horizontal=True,
                key=f"compare_{selected}",
            )
            if card.get("architecture")
            else "Capabilities"
        )
        matrix = card["features"] if section == "Capabilities" else card["architecture"]
        query = st.text_input(
            "Filter comparison rows",
            placeholder="e.g. warehouse",
            key=f"filter_{selected}",
        )
        filtered = [
            row for row in matrix if query.casefold() in " ".join(row).casefold()
        ]
        if matrix and not filtered:
            st.info("No comparison rows match your filter.")
        else:
            comparison(
                filtered,
                name,
                "Capability" if section == "Capabilities" else "Dimension",
                card.get("feature_suites") if section == "Capabilities" else None,
            )
        if card.get("evidence"):
            with st.expander("Vendor documentation"):
                for label, fact in card["evidence"].items():
                    st.markdown(f"**{label}**")
                    st.text(fact["quote"])
                    st.caption(
                        f"[Vendor source]({fact['url']}) · Checked {fact['checked'][:10]}"
                    )
    with price:
        comparison(card["pricing"], name, "Parameter")
        if card.get("edition"):
            st.caption(
                f"{card['edition']} card terms. Pricing can include user licences, cloud charges, setup fees and minimum terms. Confirm the current quote with the vendor."
            )
        points("MADTECH.AI responses", card["value"])
    with reviews:
        customer_insights(card)
        st.subheader("Ratings")
        data = card["reviews"]
        if not any(data.get(k) for k in ("ratings", "likes", "concerns", "note")):
            st.caption("Customer feedback was not provided for this card.")
        if data.get("note"):
            st.caption(data["note"])
        if data.get("ratings"):
            st.caption(data["period"])
            columns = st.columns(len(data["ratings"]))
            for col, (site, rating) in zip(columns, data["ratings"].items()):
                score, _, count = rating.partition(" ")
                col.metric(site, score)
                if count:
                    col.caption(count.strip("()"))
        a, b = st.columns(2)
        with a:
            points("What users like", data.get("likes", []))
        with b:
            points("What users dislike", data.get("concerns", []))
        earlier = card.get("earlier_voice")
        if earlier:
            with st.expander("Earlier edition · customer feedback"):
                st.caption(f"{earlier['period']} · {earlier['source']}")
                points("What users liked", earlier["likes"])
                points("Customer concerns", earlier["concerns"])
        if card.get("review_position"):
            points("MADTECH.AI response", [card["review_position"]])
    with references:
        st.caption(card["source"])
        if card.get("claims"):
            with st.expander("Which source supports each claim"):
                st.html(
                    '<div class="bc-table"><table><thead><tr><th>Claim / section</th><th>Citations</th></tr></thead><tbody>'
                    + "".join(
                        f'<tr><td>{escape(c["claim"])}</td><td>{escape(c["refs"])}</td></tr>' for c in card["claims"]
                    )
                    + "</tbody></table></div>"
                )
        for ref in card.get("citations", []):
            if valid_link(ref["url"]):
                st.html(
                    f'<p class="sd-reference"><a href="{escape(ref["url"],quote=True)}" target="_blank" rel="noopener noreferrer">{escape(ref["label"])}</a></p>'
                )
        if not card.get("citations") and not added:
            st.caption(
                "No public URLs were listed for this product in the citation companion."
            )
        if name in feeds() and st.button("Monitor current vendor sources"):
            st.session_state.monitor_company = name
            st.session_state.goto_monitor = True
            st.rerun()
    if added:
        if st.button("Edit company data"):
            editor(card, gate, card)
        st.download_button(
            "Download card data",
            json.dumps(card, indent=2),
            file_name="battlecard.json",
            mime="application/json",
        )
