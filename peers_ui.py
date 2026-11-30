"""Peer comparison and ratings & rankings views."""

from collections import Counter
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from intelligence_ui import INK, INK_2, SURFACE, TEAL, feature_rows, styled
from profiles import INDUSTRIES, TYPES, canonical_cards, company_table, profile, rank

# Industry colours: first three slots of the validated categorical palette.
INDUSTRY_COLORS = ["#2a78d6", "#eb6834", "#1baf7a"]
CHIP = {
    "Supported": ("✓", "sup"),
    "Limited": ("!", "lim"),
    "Unavailable": ("✗", "una"),
    "Unverified": ("?", "unv"),
}


def header(title, blurb, label="Market intelligence"):
    st.html(f'<div class="sd-heading">MADTECH.AI Battlecard Dashboard <span>{escape(label)}</span></div>')
    st.html(
        f"""<section class="sd-dashboard-heading"><div class="sd-label">July 2026 research edition</div>
        <h1>{escape(title)}</h1><p>{escape(blurb)}</p></section>"""
    )


def classification_filters(table, key, with_category=True):
    cols = st.columns(3 if with_category else 2)
    types = cols[0].multiselect(
        "Type", [t for t in TYPES if t in set(table.Type)], placeholder="All types", key=f"{key}_type"
    )
    industries = cols[1].multiselect(
        "Industry served",
        [i for i in INDUSTRIES if i in set(table.Industry)],
        placeholder="All industries",
        key=f"{key}_industry",
    )
    view = table
    if types:
        view = view[view.Type.isin(types)]
    if industries:
        view = view[view.Industry.isin(industries)]
    if with_category:
        cats = cols[2].multiselect(
            "Category", sorted(view.Category.unique()), placeholder="All categories", key=f"{key}_category"
        )
        if cats:
            view = view[view.Category.isin(cats)]
    return view


def landscape_chart(view):
    data = view.groupby(["Type", "Industry"]).size().reset_index(name="Companies")
    data["Order"] = data.Industry.map({v: i for i, v in enumerate(INDUSTRIES)})
    order = [t for t in TYPES if t in set(data.Type)] + sorted(set(data.Type) - set(TYPES))
    totals = data.groupby("Type").Companies.sum().reset_index()
    y = alt.Y("Type:N", sort=order, title=None, axis=alt.Axis(labelColor=INK, labelFontWeight=500, labelLimit=200))
    bars = (
        alt.Chart(data)
        .mark_bar(height=20, stroke=SURFACE, strokeWidth=2)
        .encode(
            y=y,
            x=alt.X(
                "Companies:Q",
                stack="zero",
                title="Companies",
                axis=alt.Axis(tickMinStep=1, gridDash=[2, 3]),
                scale=alt.Scale(domain=[0, float(totals.Companies.max()) * 1.15], nice=False),
            ),
            color=alt.Color(
                "Industry:N",
                scale=alt.Scale(domain=INDUSTRIES, range=INDUSTRY_COLORS),
                sort=INDUSTRIES,
            ),
            order=alt.Order("Order:Q"),
            tooltip=["Type:N", "Industry:N", "Companies:Q"],
        )
    )
    labels = (
        alt.Chart(totals)
        .mark_text(align="left", dx=8, fontSize=12.5, fontWeight=600, color=INK)
        .encode(y=y, x=alt.X("Companies:Q", axis=None), text="Companies:Q")
    )
    return styled((bars + labels).properties(height=alt.Step(32)))


def matrix_html(cards, capabilities):
    """Capabilities down the side; MADTECH.AI and selected peers across."""
    rows = feature_rows(cards)
    by = {(r["Company"], r["Capability"]): r["Status"] for r in rows}
    mad = {}
    for r in rows:
        mad.setdefault(r["Capability"], Counter())[r["MADTECH.AI"]] += 1
    caps = [c for c in capabilities if any(c == r["Capability"] for r in rows)]

    def chip(status):
        icon, cls = CHIP[status]
        return f'<span class="pc-chip {cls}">{icon} {status}</span>'

    head = "".join(f"<th>{escape(c['name'])}</th>" for c in cards)
    body = []
    for cap in caps:
        madtech = mad[cap].most_common(1)[0][0] if cap in mad else "Unverified"
        cells = "".join(
            f"<td>{chip(by[(c['name'], cap)]) if (c['name'], cap) in by else '<span class=pc-na>Not assessed</span>'}</td>"
            for c in cards
        )
        body.append(f'<tr><th scope="row">{escape(cap)}</th><td class="pc-mad">{chip(madtech)}</td>{cells}</tr>')
    return (
        '<div class="pc-wrap"><table class="pc-matrix"><thead><tr><th>Capability</th>'
        f'<th class="pc-mad">MADTECH.AI</th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
    )


def peer_comparison():
    header(
        "Peer comparison",
        "Break out competitors by type, industry served, category and capability, then compare chosen peers side by side.",
    )
    cards = canonical_cards()
    every = sorted({r["Capability"] for r in feature_rows(cards)})
    capabilities = st.multiselect(
        "Capabilities to compare", every, placeholder="All capabilities", key="peer_caps"
    )
    table = company_table(cards, capabilities or None)
    view = classification_filters(table, "peer")

    m = st.columns(4)
    m[0].metric("Companies in view", len(view))
    m[1].metric("Types represented", view.Type.nunique())
    score = view["Capability score"].mean()
    m[2].metric("Avg. capability score", f"{score:.0%}" if pd.notna(score) else "—")
    rating = view[["G2", "Capterra"]].mean(axis=1).mean()
    m[3].metric("Avg. customer rating", f"{rating:.1f} / 5" if pd.notna(rating) else "—")

    if view.empty:
        st.info("No companies match these filters.")
        return

    with st.container(border=True):
        st.subheader("Landscape by type and industry")
        st.caption("Companies in the current selection, split by the industry they serve.")
        st.altair_chart(landscape_chart(view), width="stretch")

    with st.container(border=True):
        st.subheader("Peer table")
        st.caption(
            "Capability score = (supported + half of limited) ÷ capabilities assessed"
            + (" for the selected capabilities." if capabilities else ".")
            + " Click a column header to sort."
        )
        cols = ["Company", "Type", "Category", "Industry", "Capability score", "Supported", "Limited",
                "Unavailable", "Unverified", "G2", "Capterra"]
        st.dataframe(
            view[cols].sort_values(["Capability score", "Supported"], ascending=False),
            hide_index=True,
            width="stretch",
            column_config={
                "Capability score": st.column_config.ProgressColumn(
                    "Capability score", format="percent", min_value=0, max_value=1
                ),
                "G2": st.column_config.NumberColumn("G2", format="%.1f ★"),
                "Capterra": st.column_config.NumberColumn("Capterra", format="%.1f ★"),
            },
        )

    with st.container(border=True):
        st.subheader("Head-to-head")
        st.caption("Pick up to six peers. MADTECH.AI is always shown first.")
        ranked = view.sort_values(["Capability score", "Supported"], ascending=False).Company.tolist()
        picks = st.multiselect(
            "Peers", ranked, default=ranked[:4], max_selections=6, key="peer_picks", label_visibility="collapsed"
        )
        if picks:
            by_name = {c["name"]: c for c in cards}
            st.html(matrix_html([by_name[p] for p in picks], capabilities or every))
            st.html(
                '<div class="pc-legend">'
                + "".join(f'<span class="pc-chip {c}">{i} {s}</span>' for s, (i, c) in CHIP.items())
                + "</div>"
            )
        else:
            st.info("Choose at least one peer to compare.")


def rank_chart(top):
    data = top.assign(Score=(top.Composite * 100).round(0))
    data["Label"] = data.Score.map(lambda v: f"{v:.0f}")
    y = alt.Y(
        "Company:N",
        sort=list(data.Company),
        title=None,
        axis=alt.Axis(labelColor=INK, labelFontWeight=500, labelLimit=220),
    )
    bars = (
        alt.Chart(data)
        .mark_bar(height=16, cornerRadiusEnd=4)
        .encode(
            y=y,
            x=alt.X(
                "Score:Q",
                title="Composite score (0–100)",
                scale=alt.Scale(domain=[0, 105], nice=False),
                axis=alt.Axis(values=[0, 25, 50, 75, 100], gridDash=[2, 3]),
            ),
            color=alt.Color(
                "Basis:N",
                scale=alt.Scale(
                    domain=["Capabilities + ratings", "Capabilities only"], range=[TEAL, "#9FD3CB"]
                ),
            ),
            tooltip=[
                alt.Tooltip("Rank:Q"),
                alt.Tooltip("Company:N"),
                alt.Tooltip("Type:N"),
                alt.Tooltip("Industry:N"),
                alt.Tooltip("Score:Q", title="Composite"),
                alt.Tooltip("Capability score:Q", format=".0%"),
                alt.Tooltip("Rating:Q", format=".1f", title="Avg. rating"),
                alt.Tooltip("Reviews:Q", title="Review count"),
                alt.Tooltip("Basis:N"),
            ],
        )
    )
    labels = (
        alt.Chart(data)
        .mark_text(align="left", dx=7, fontSize=12, fontWeight=600, color=INK_2)
        .encode(y=y, x=alt.X("Score:Q", axis=None), text="Label:N")
    )
    return styled((bars + labels).properties(height=alt.Step(28)))


def rankings():
    header(
        "Ratings & rankings",
        "Rank competitors on documented capabilities and customer ratings, overall or within a peer group.",
    )
    table = company_table()
    view = classification_filters(table, "rank", with_category=False)
    weight = st.slider(
        "Weight on capabilities vs. customer ratings",
        min_value=0,
        max_value=100,
        value=60,
        step=10,
        format="%d%% capabilities",
        help="The rest of the weight goes to the average of G2 and Capterra ratings.",
        key="rank_weight",
    )
    if view.empty:
        st.info("No companies match these filters.")
        return
    ranked = rank(view, weight / 100)
    st.caption(
        f"Composite = {weight}% capability score + {100 - weight}% customer rating (G2 and Capterra, out of 5). "
        "Ratings are weighted by review count, so a score from a handful of reviews leans toward the market average. "
        "Companies without a rating are ranked on capabilities alone and shown in a lighter shade."
    )

    m = st.columns(4)
    leader = ranked.iloc[0]
    m[0].metric("Companies ranked", len(ranked))
    m[1].metric(f"Top ranked · {leader.Composite * 100:.0f}/100", leader.Company)
    m[2].metric("With customer ratings", int((ranked.Basis == "Capabilities + ratings").sum()))
    best = ranked.dropna(subset=["Weighted rating"]).sort_values("Weighted rating", ascending=False)
    m[3].metric(
        f"Highest rated · {best.iloc[0].Rating:.1f}/5" if len(best) else "Highest rated",
        best.iloc[0].Company if len(best) else "—",
        help="Highest review-weighted rating, so scores from a handful of reviews don't dominate.",
    )

    left, right = st.columns([3, 2], gap="large")
    with left, st.container(border=True):
        st.subheader("Top 15")
        st.altair_chart(rank_chart(ranked.head(15)), width="stretch")
    with right, st.container(border=True):
        st.subheader("Leaders by type")
        rows = []
        for t in [t for t in TYPES if t in set(ranked.Type)]:
            top = ranked[ranked.Type == t].head(3)
            names = " · ".join(
                f"<b>{i + 1}.</b> {escape(n)}" for i, n in enumerate(top.Company)
            )
            rows.append(f'<div class="rk-type"><div class="rk-label">{escape(t)}</div><div>{names}</div></div>')
        st.html("".join(rows))

    with st.container(border=True):
        st.subheader("Full leaderboard")
        cols = ["Rank", "Rank in type", "Company", "Type", "Industry", "Composite", "Capability score",
                "G2", "Capterra", "Reviews", "Basis"]
        out = ranked[cols].assign(Composite=(ranked.Composite * 100).round(1))
        st.dataframe(
            out,
            hide_index=True,
            width="stretch",
            column_config={
                "Composite": st.column_config.ProgressColumn("Composite", format="%.0f", min_value=0, max_value=100),
                "Capability score": st.column_config.NumberColumn("Capability score", format="percent"),
                "G2": st.column_config.NumberColumn("G2", format="%.1f ★"),
                "Capterra": st.column_config.NumberColumn("Capterra", format="%.1f ★"),
            },
        )
        st.download_button(
            "Download leaderboard (CSV)",
            out.to_csv(index=False).encode(),
            "madtech_competitor_rankings.csv",
            "text/csv",
            icon=":material/download:",
        )


def classification_chips(name):
    """Type, category and industry chips for a battlecard cover."""
    p = profile(name)
    parts = [p["type"], p["category"], p["subcategory"], f"Serves: {p['industry']}"]
    return '<div class="bc-tags">' + "".join(
        f"<span>{escape(x)}</span>" for x in parts if x and x != "Unclassified"
    ) + "</div>"
