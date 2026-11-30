from datetime import datetime, timezone
import re

import altair as alt
import pandas as pd
import streamlit as st

from battlecards import library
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
# Validated for colour-vision deficiency; Unverified is a deliberate neutral.
COLORS = ["#0E9384", "#E39B2F", "#C9574B", "#C3CDD5"]
TEAL = COLORS[0]
INK = "#172931"
INK_2 = "#536672"
GRID = "#E6ECEF"
SURFACE = "#FFFFFF"
OUTCOMES = ["Unchanged", "Changed", "Unavailable", "Baseline"]
OUTCOME_COLORS = [TEAL, "#E39B2F", "#C9574B", "#8A99A8"]


def styled(chart):
    """Shared chart chrome: quiet grid, readable labels, legend on top."""
    return (
        chart.configure(background="transparent", font="Source Sans Pro, system-ui, sans-serif")
        .configure_view(stroke=None)
        .configure_axis(
            labelColor=INK_2,
            titleColor=INK_2,
            labelFontSize=12.5,
            titleFontSize=12,
            titleFontWeight=500,
            titlePadding=10,
            gridColor=GRID,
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
            symbolType="square",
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


def dashboard():
    cards = library()
    st.html(
        '<div class="sd-heading">MADTECH.AI Battlecard Dashboard <span>Market intelligence</span></div>'
    )
    st.html(
        """<section class="sd-dashboard-heading">
        <div class="sd-label">July 2026 research edition</div><h1>Competitive landscape</h1>
        <p>Compare product capabilities and review the evidence behind each assessment.</p>
        </section>"""
    )
    from profiles import INDUSTRIES, TYPES, profile

    canonical = [c for c in cards.values() if c.get("edition")]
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
        st.subheader("How products compare")
        st.caption(
            "Up to 12 products, ranked by supported capabilities. Each segment counts assessments in the current selection."
        )
        counts = (
            selected.groupby(["Company", "Status"])
            .size()
            .unstack(fill_value=0)
            .reindex(columns=STATES, fill_value=0)
        )
        top = counts.sort_values(
            ["Supported", "Limited"], ascending=False, kind="stable"
        ).head(12)
        chartdata = top.reset_index().melt(
            id_vars="Company", var_name="Status", value_name="Assessments"
        )
        chartdata["Order"] = chartdata.Status.map({v: i for i, v in enumerate(STATES)})
        chartdata = chartdata[chartdata.Assessments > 0]
        totals = top.sum(axis=1)
        chartdata["Total"] = chartdata.Company.map(totals)
        chartdata["Share"] = chartdata.Assessments / chartdata.Total
        y = alt.Y(
            "Company:N",
            sort=list(top.index),
            title=None,
            axis=alt.Axis(labelLimit=200, labelOverlap=False, labelFontWeight=500, labelColor=INK),
        )
        bars = (
            alt.Chart(chartdata)
            .mark_bar(height=18, stroke=SURFACE, strokeWidth=2)
            .encode(
                y=y,
                x=alt.X(
                    "Assessments:Q",
                    stack="zero",
                    title="Capability assessments",
                    scale=alt.Scale(domain=[0, float(totals.max()) * 1.25], nice=False),
                    axis=alt.Axis(tickMinStep=1, grid=True, gridDash=[2, 3]),
                ),
                color=alt.Color("Status:N", scale=alt.Scale(domain=STATES, range=COLORS)),
                order=alt.Order("Order:Q"),
                tooltip=[
                    alt.Tooltip("Company:N"),
                    alt.Tooltip("Status:N"),
                    alt.Tooltip("Assessments:Q"),
                    alt.Tooltip("Share:Q", title="Share of assessments", format=".0%"),
                ],
            )
        )
        supported = top.reset_index()[["Company", "Supported"]]
        supported["Total"] = supported.Company.map(totals)
        supported["Label"] = supported.Supported.astype(str) + " supported"
        labels = (
            alt.Chart(supported)
            .mark_text(align="left", dx=8, fontSize=12, fontWeight=600, color="#0B6F64")
            .encode(y=y, x=alt.X("Total:Q", axis=None), text="Label:N")
        )
        chart = (bars + labels).properties(height=alt.Step(30))
        st.altair_chart(styled(chart), width="stretch")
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
            if all(key in scores for key in ("G2", "Capterra")):
                ratings.append(
                    {
                        "Company": card["name"],
                        **{
                            key: float(scores[key].split("/")[0])
                            for key in ("G2", "Capterra")
                        },
                    }
                )
        st.caption(
            "Source-edition ratings on a five-point scale. Only products with numeric scores on both platforms are plotted."
        )
        if ratings:
            frame = pd.DataFrame(ratings)
            low = max(0.0, min(frame.G2.min(), frame.Capterra.min()) - 0.2)
            low = float(int(low * 2) / 2)
            domain = [low, 5]
            x = alt.X("G2:Q", title="G2 rating", scale=alt.Scale(domain=domain, nice=False))
            yy = alt.Y("Capterra:Q", title="Capterra rating", scale=alt.Scale(domain=domain, nice=False))
            parity = (
                alt.Chart(pd.DataFrame({"G2": domain, "Capterra": domain}))
                .mark_line(color="#AEBBC4", strokeDash=[4, 4], strokeWidth=1.5)
                .encode(x=x, y=yy)
            )
            points = (
                alt.Chart(frame)
                .mark_circle(size=150, color=TEAL, opacity=0.85, stroke=SURFACE, strokeWidth=1.5)
                .encode(x=x, y=yy, tooltip=["Company:N", "G2:Q", "Capterra:Q"])
            )
            # Name the products furthest from the pack.
            frame["Gap"] = (frame.G2 + frame.Capterra)
            outliers = frame.nsmallest(min(4, len(frame)), "Gap")
            names = (
                alt.Chart(outliers)
                .mark_text(align="left", dx=9, fontSize=12, color=INK_2)
                .encode(x=x, y=yy, text="Company:N")
            )
            st.caption("Dashed line marks equal scores on both sites. The lowest-rated products are named.")
            st.altair_chart(styled((parity + points + names).properties(height=380)), width="stretch")
            with st.expander("Rating details"):
                st.dataframe(ratings, hide_index=True)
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
        st.subheader("Capability coverage")
        st.caption(
            "Share marked supported among cards assessing each capability. Hover for the numerator and denominator."
        )
        by_cap = (
            selected.assign(yes=selected.Status.eq("Supported"))
            .groupby("Capability")
            .yes.agg(["sum", "count"])
            .reset_index()
        )
        by_cap["Share"] = by_cap["sum"] / by_cap["count"]
        by_cap["Sample"] = by_cap["count"].map(
            lambda n: "5+ products assessed" if n >= 5 else "Fewer than 5 assessed"
        )
        by_cap["Label"] = by_cap.apply(
            lambda r: f"{r.Share:.0%}  ·  {int(r['sum'])} of {int(r['count'])}", axis=1
        )
        # Well-sampled capabilities first; thin samples sink below them.
        by_cap["Solid"] = by_cap["count"] >= 5
        order = list(
            by_cap.sort_values(["Solid", "Share", "count"], ascending=False).Capability
        )
        y = alt.Y(
            "Capability:N",
            sort=order,
            title=None,
            axis=alt.Axis(labelLimit=260, labelOverlap=False, labelColor=INK),
        )
        x = alt.X(
            "Share:Q",
            title="Share of assessments marked supported",
            axis=alt.Axis(format="%", values=[0, 0.25, 0.5, 0.75, 1], gridDash=[2, 3]),
            scale=alt.Scale(domain=[0, 1.18]),
        )
        bar = (
            alt.Chart(by_cap)
            .mark_bar(height=12, cornerRadius=6)
            .encode(
                x=x,
                y=y,
                color=alt.Color(
                    "Sample:N",
                    scale=alt.Scale(
                        domain=["5+ products assessed", "Fewer than 5 assessed"],
                        range=[TEAL, "#9FD3CB"],
                    ),
                ),
                tooltip=[
                    "Capability",
                    alt.Tooltip("sum:Q", title="Supported"),
                    alt.Tooltip("count:Q", title="Assessed"),
                    alt.Tooltip("Share:Q", format=".0%"),
                ],
            )
        )
        text = (
            alt.Chart(by_cap)
            .mark_text(align="left", dx=8, fontSize=12, color=INK_2)
            .encode(y=y, x=x, text="Label:N")
        )
        st.altair_chart(
            styled((bar + text).properties(height=alt.Step(28))), width="stretch"
        )
    company = st.selectbox("Explore a battlecard", sorted(c["name"] for c in canonical))
    if st.button("Open battlecard"):
        st.session_state.open_company = next(
            k for k, c in cards.items() if c["name"] == company and c.get("edition")
        )
        st.rerun()


def monitor():
    init_monitor()
    st.html(
        '<div class="sd-heading">MADTECH.AI Battlecard Dashboard <span>Product intelligence</span></div>'
    )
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
