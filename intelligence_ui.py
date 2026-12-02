from datetime import datetime, timezone
import re

import altair as alt
import pandas as pd
import streamlit as st

from market_ui import market_summary
from battlecards import card_label, library
from viz import STATUS_COLORS, bar_list, card_head, legend, pill, segmented_rows
from product_monitor import (
    feeds,
    history,
    init_monitor,
    refresh,
    utc,
    latest_checks,
    last_success,
)

STATES = ["Supported", "Limited", "Unavailable", "Unverified"]
# Status labels accompany each color in the charts.
COLORS = ["#2471F8", "#AD741C", "#A64040", "#BBC7D9"]
BLUE = "#2471F8"
LIGHT_BLUE = "#ABA0E5"
INK = "#192C58"
INK_2 = "#475978"
GRID = "#E1EAF5"
SURFACE = "#FFFFFF"
OUTCOMES = ["Unchanged", "Changed", "Unavailable", "Baseline"]
OUTCOME_COLORS = [BLUE, "#AD741C", "#A64040", "#8A99A8"]


def styled(chart):
    """Shared chart chrome: quiet grid, readable labels, legend on top."""
    return (
        chart.configure(background="transparent", font="DM Sans, sans-serif")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=INK_2,
            titleColor=INK_2,
            labelFontSize=12.5,
            titleFontSize=12,
            titleFontWeight=500,
            titlePadding=10,
            gridColor=GRID,
            gridDash=[3, 4],
            domain=False,
            ticks=False,
            labelPadding=8,
        )
        .configure_legend(
            orient="top",
            direction="horizontal",
            title=None,
            labelColor=INK,
            labelFontSize=13,
            symbolType="circle",
            symbolSize=140,
            columnPadding=18,
            padding=0,
            offset=14,
        )
    )


def support(text):
    s = text.strip()
    if re.search(
        r"not verified|unverified|confirm before|not publicly confirmed|not captured|not confirmed|insufficient evidence",
        s,
        re.I,
    ) or re.fullmatch(r"[✓!✗]?\s*[0-5]\.\d", s):
        return "Unverified"
    if s.startswith(("✓", "✅", "V  ", "Supported")) or s == "Documented":
        return "Supported"
    if s.startswith(("!", "⚠", "Limited")):
        return "Limited"
    if s.startswith(("✗", "❌", "X  ", "Unavailable")):
        return "Unavailable"
    return "Unverified"


def feature_rows(cards):
    return [
        {
            "Company": c["name"],
            "Capability": (
                "Pre-built data connectors"
                if label.lower()
                in {"pre-built marketing data connectors", "pre-built data connectors"}
                else label
            ),
            "Status": support(v),
            "MADTECH.AI": support(m),
        }
        for c in cards
        for label, v, m in c["features"]
    ]


def choose_battlecard():
    key = st.session_state.get("landscape_company")
    if key:
        st.session_state.open_company = key


def dashboard(peers_page, chat_page):
    cards = library()
    st.html(
        """<section class="sd-dashboard-heading">
        <div class="sd-label">July 2026 research edition</div><h1>Competitive <em>landscape</em></h1>
        <p>Compare product capabilities and review the evidence behind each assessment.</p>
        </section>"""
    )
    search, compare, chat = st.columns([3, 1.2, 1], vertical_alignment="bottom")
    search.selectbox(
        "Open a battlecard", sorted(cards, key=lambda k: card_label(cards, k).casefold()),
        index=None, placeholder="Search by company name…",
        format_func=lambda key: card_label(cards, key),
        key="landscape_company", on_change=choose_battlecard,
    )
    compare.page_link(peers_page, label="Compare companies", icon=":material/compare_arrows:")
    chat.page_link(chat_page, label="Ask MADi", icon=":material/forum:")
    view = st.segmented_control(
        "Landscape view", ["Competitor overview", "Market updates"],
        default="Competitor overview", label_visibility="collapsed",
    )
    if view == "Market updates":
        market_summary(cards)
        return
    from profiles import INDUSTRIES, TYPES, canonical_cards, profile

    canonical = canonical_cards(cards)
    f1, f2, f3 = st.columns([1, 1, 2])
    types = f1.multiselect("Type", TYPES, placeholder="All types", key="dash_type")
    industries = f2.multiselect("Industry served", INDUSTRIES, placeholder="All industries", key="dash_industry")
    canonical = [
        c
        for c in canonical
        if (not types or profile(c["name"])["type"] in types)
        and (not industries or profile(c["name"])["industry"] in industries)
    ]
    if not canonical:
        st.info("No companies match these filters.")
        return
    records = pd.DataFrame(feature_rows(canonical))
    choices = sorted(records["Capability"].unique())
    selection = f3.multiselect(
        "Capabilities to compare", choices, placeholder="All capabilities"
    )
    selected = records[records["Capability"].isin(selection)] if selection else records
    metrics = st.columns(3)
    metrics[0].metric("Products in view", selected.Company.nunique())
    metrics[1].metric("Capability assessments", f"{len(selected):,}")
    metrics[2].metric(
        "Unverified assessments", int((selected.Status == "Unverified").sum())
    )
    with st.container(border=True):
        st.html(
            card_head(
                "How products compare",
                "Top 12 products by supported capabilities. Hover or tap a segment to see exactly which capabilities are supported, limited, unavailable or unverified.",
            )
        )
        counts = (
            selected.groupby(["Company", "Status"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=STATES, fill_value=0)
        )
        top = counts.sort_values(["Supported", "Limited"], ascending=False, kind="stable").head(12)
        # Which capabilities sit behind each count, for the hover cards.
        named = (
            selected.groupby(["Company", "Status"])["Capability"]
            .apply(lambda s: sorted(set(s), key=str.casefold))
            .to_dict()
        )
        st.html(legend([(s, STATUS_COLORS[s]) for s in STATES]))
        st.html(
            segmented_rows(
                [
                    {
                        "label": name,
                        "counts": row.to_dict(),
                        "details": {s: named.get((name, s), []) for s in STATES},
                        "right": pill(f"{int(row['Supported'])} supported"),
                    }
                    for name, row in top.iterrows()
                ],
                STATES,
                STATUS_COLORS,
                int(top.sum(axis=1).max()),
                "assessments",
            )
        )
        with st.expander("View all products and counts"):
            st.dataframe(counts, width="stretch")
    analysis = st.segmented_control(
        "Detailed analysis",
        ["Capability coverage", "Customer ratings", "Recent source checks"],
        default="Capability coverage",
        selection_mode="single",
    )
    if analysis == "Customer ratings":
        ratings = []
        for card in canonical:
            if card["name"] not in counts.index:
                continue
            scores = card["reviews"].get("ratings", {})
            parsed = {}
            for key in ("G2", "Capterra"):
                m = re.search(r"(\d(?:\.\d+)?)\s*/\s*5", str(scores.get(key, "")))
                if m:
                    parsed[key] = float(m.group(1))
            if len(parsed) == 2:
                ratings.append({"Company": card["name"], **parsed})
        with st.container(border=True):
            st.html(
                card_head(
                    "G2 vs. Capterra ratings",
                    "Products rated on both sites. Points above the dashed line score higher on Capterra; the lowest-rated are named.",
                )
            )
            if ratings:
                frame = pd.DataFrame(ratings)
                low = float(int(max(0.0, min(frame.G2.min(), frame.Capterra.min()) - 0.2) * 2) / 2)
                domain = [low, 5]
                x = alt.X("G2:Q", title="G2 rating", scale=alt.Scale(domain=domain, nice=False))
                yy = alt.Y("Capterra:Q", title="Capterra rating", scale=alt.Scale(domain=domain, nice=False))
                parity = (
                    alt.Chart(pd.DataFrame({"G2": domain, "Capterra": domain}))
                    .mark_line(color="#B9A4F5", strokeDash=[5, 5], strokeWidth=1.5)
                    .encode(x=x, y=yy)
                )
                points = (
                    alt.Chart(frame)
                    .mark_circle(size=170, color=BLUE, opacity=0.9, stroke=SURFACE, strokeWidth=2)
                    .encode(x=x, y=yy, tooltip=["Company:N", "G2:Q", "Capterra:Q"])
                )
                frame["Sum"] = frame.G2 + frame.Capterra
                names = (
                    alt.Chart(frame.nsmallest(min(4, len(frame)), "Sum"))
                    .mark_text(align="left", dx=11, fontSize=12.5, fontWeight=500, color=INK)
                    .encode(x=x, y=yy, text="Company:N")
                )
                st.altair_chart(styled((parity + points + names).properties(height=400)), width="stretch")
                with st.expander("Rating details"):
                    st.dataframe(frame.drop(columns="Sum"), hide_index=True)
            else:
                st.info("No products in this selection have both ratings.")
    elif analysis == "Recent source checks":
        init_monitor()
        latest = latest_checks()
        st.caption(
            "Latest observations across monitored sources, independent of the capability filter."
        )
        if latest:
            st.dataframe(
                [
                    {
                        "Product": r["company"],
                        "Checked": utc(r["ts"]),
                        "Result": r["outcome"],
                        "Source": r["url"],
                    }
                    for r in latest
                ],
                hide_index=True,
            )
        else:
            st.info("No source checks recorded yet.")
        if st.button("Open live monitor"):
            st.session_state.goto_monitor = True
            st.rerun()
    else:
        by_cap = (
            selected.assign(yes=selected.Status.eq("Supported"))
            .groupby("Capability")
            .yes.agg(["sum", "count"])
            .reset_index()
        )
        by_cap["Share"] = by_cap["sum"] / by_cap["count"]
        by_cap["Solid"] = by_cap["count"] >= 5
        by_cap = by_cap.sort_values(["Solid", "Share", "count"], ascending=False)
        with st.container(border=True):
            st.html(
                card_head(
                    "Capability coverage",
                    "Share of assessed products marked supported for each capability. Greyed rows rest on fewer than 5 products.",
                )
            )
            st.html(
                bar_list(
                    [
                        {
                            "label": r.Capability,
                            "value": r.Share,
                            "display": f"{r.Share:.0%}",
                            "sub": f"{int(r['sum'])} of {int(r['count'])}",
                            "muted": not r.Solid,
                            "tip": f"{r.Capability}: {int(r['sum'])} of {int(r['count'])} products supported",
                        }
                        for _, r in by_cap.iterrows()
                    ],
                    max_value=1,
                )
            )


def monitor():
    init_monitor()
    st.title("Live source monitor")
    st.caption(
        "Track selected text on product and pricing pages, or the published version of a vendor SDK. Each check keeps its source and timestamp."
    )
    names = sorted(feeds())
    company = st.selectbox(
        "Product to monitor",
        names,
        index=names.index("Fivetran"),
        key="monitor_company",
    )
    auto = st.toggle("Check every 5 minutes while this view is open", value=False)

    @st.fragment(run_every="5m" if auto else None)
    def panel():
        pressed = st.button(
            "Refresh sources now", type="primary", icon=":material/refresh:"
        )
        if pressed or auto:
            with st.spinner("Checking vendor sources…"):
                refresh(company, pressed)
        rows = history(company)
        for src in feeds()[company]:
            checks = [r for r in rows if r["url"] == src["url"]]
            with st.container(border=True):
                st.subheader(src["label"])
                st.link_button("Open source", src["url"])
                if not checks:
                    st.caption("Awaiting first check.")
                    continue
                latest = checks[0]
                st.caption(f"{latest['outcome']} · Checked {utc(latest['ts'])}")
                if latest["outcome"] == "Unavailable":
                    st.warning(latest["summary"])
                good = [c for c in checks if c["digest"]]
                if not good:
                    older = last_success(src["url"])
                    if older:
                        good = [older]
                if good:
                    if good[0]["id"] != latest["id"]:
                        st.caption(
                            "Last successful observation · " + utc(good[0]["ts"])
                        )
                    st.text(good[0]["summary"])
                    if good[0]["outcome"] == "Changed" and len(good) > 1:
                        with st.expander("Previous observation"):
                            st.text(good[1]["summary"])
        if rows:
            st.subheader("Observation history")
            series = pd.DataFrame(
                [
                    {
                        "Checked (UTC)": datetime.fromtimestamp(r["ts"], timezone.utc),
                        "Outcome": r["outcome"],
                    }
                    for r in rows
                ]
            )
            trend = (
                alt.Chart(series)
                .mark_bar()
                .encode(
                    x=alt.X(
                        "Checked (UTC):T",
                        title="Check date (UTC)",
                        timeUnit="utcyearmonthdate",
                    ),
                    y=alt.Y(
                        "count():Q", title="Source checks", axis=alt.Axis(tickMinStep=1)
                    ),
                    color=alt.Color(
                        "Outcome:N", scale=alt.Scale(domain=OUTCOMES, range=OUTCOME_COLORS)
                    ),
                    tooltip=["Outcome:N", "count():Q"],
                )
            )
            st.altair_chart(
                styled(trend.mark_bar(cornerRadiusEnd=4, stroke=SURFACE, strokeWidth=1).properties(height=180)),
                width="stretch",
            )
            st.dataframe(
                [
                    {
                        "Checked": utc(r["ts"]),
                        "Outcome": r["outcome"],
                        "Source": r["url"],
                    }
                    for r in rows[:30]
                ],
                hide_index=True,
                width="stretch",
            )
        st.caption(
            "Manual checks share a 30-second cooldown. A change means the tracked excerpt or version changed. Review the source before updating a battlecard."
        )

    panel()
