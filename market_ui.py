"""Scheduled market research for the dashboard and discovery queue."""

from http.client import HTTPException
import json
import time

import streamlit as st

from app import DATA, database
from battlecards import identity, read_json
from market_scan import SNAPSHOT_URL
from product_monitor import utc


@st.cache_data(ttl=300, show_spinner=False)
def latest_scan():
    DATA.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS market_cache (id INTEGER PRIMARY KEY, checked INTEGER, body TEXT)"
        )
        try:
            report = read_json(SNAPSHOT_URL, 8_000_000)
            if (
                report["version"] != 1
                or not isinstance(report["sources"], list)
                or not isinstance(report["candidates"], list)
            ):
                raise ValueError("Unsupported snapshot")
            db.execute(
                "INSERT INTO market_cache VALUES (1,?,?) ON CONFLICT(id) DO UPDATE SET "
                "checked=excluded.checked, body=excluded.body WHERE excluded.checked >= market_cache.checked",
                (report["checked"], json.dumps(report)),
            )
            offline = False
        except (OSError, KeyError, TypeError, ValueError, HTTPException):
            offline = True
        row = db.execute("SELECT body FROM market_cache WHERE id=1").fetchone()
    return (json.loads(row[0]) if row else None), offline


def scan_status(report, offline):
    if not report:
        st.info(
            "The scheduled market scan is unavailable. Manual source checks and directory search are available."
        )
        return
    st.caption("Last market scan · " + utc(report["checked"]))
    if offline:
        st.warning(
            "Showing the last downloaded scan. The latest snapshot could not be reached."
        )
    elif time.time() - report["checked"] > 86400:
        st.warning("The latest published scan is over a day old.")


def leads_for(report, cards):
    known = {identity(c["name"]) for c in cards.values()}
    return [c for c in report["candidates"] if identity(c["name"]) not in known]


@st.fragment(run_every="5m")
def market_summary(cards):
    report, offline = latest_scan()
    with st.container(border=True):
        st.subheader("Scheduled market activity")
        scan_status(report, offline)
        if not report:
            return
        rows = report["sources"]
        changes = sum(r["status"] == "Changed" for r in rows)
        unavailable = sum(r["status"] == "Unavailable" for r in rows)
        leads = leads_for(report, cards)
        a, b, c = st.columns(3)
        a.metric("Changed this scan", changes)
        b.metric("Sources unavailable", f"{unavailable} / {len(rows)}")
        c.metric("Products to review", len(leads))
        st.caption(
            "Online observations across the catalog. The comparison charts below use reviewed battlecards."
        )
        with st.expander("Browse scheduled source checks"):
            status = st.selectbox(
                "Check result",
                ["All", "Changed", "Baseline", "Unchanged", "Unavailable"],
            )
            matching = [r for r in rows if status == "All" or r["status"] == status]
            st.dataframe(
                [
                    {
                        "Product": r["company"],
                        "Source type": r["label"],
                        "Result": r["status"],
                        "Latest successful reading": r.get("text", ""),
                        "Reading date (UTC)": (
                            utc(r["observed"]) if r.get("observed") else ""
                        ),
                        "Source": r["url"],
                    }
                    for r in matching
                ],
                column_config={"Source": st.column_config.LinkColumn("Source")},
                hide_index=True,
                width="stretch",
            )
        if leads and st.button("Review discovered products"):
            st.session_state.goto_discovery = True
            st.rerun()


def discovery_queue(cards):
    report, offline = latest_scan()
    st.subheader("Discovered products")
    scan_status(report, offline)
    if not report:
        return None
    st.caption(
        " · ".join(
            f"{source} — {status}" for source, status in report["directories"].items()
        )
    )
    candidates = leads_for(report, cards)
    if not candidates:
        st.caption("No new directory matches awaiting review.")
        return None
    selected = st.selectbox(
        f"Candidates awaiting review ({len(candidates)})",
        candidates,
        format_func=lambda r: r["name"],
    )
    st.text(selected["description"])
    st.caption(
        f"Reason for match · {selected['reason']} · First seen {utc(selected['first_seen'])} · Last seen {utc(selected['last_seen'])}"
    )
    st.link_button(f"View listing in {selected['provider']}", selected["url"])
    return selected if st.button("Review as a battlecard", type="primary") else None
