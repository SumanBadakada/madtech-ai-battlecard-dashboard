"""Brand-styled HTML chart components (MADTECH.AI look).

Bars are plain HTML so they share the app's typography and get hover
tooltips without a plotting library. Styles live in streamlit_ui.css (.vz-*).
"""

from html import escape

# Brand tokens follow the app theme (MADTECH.AI homepage): blue #2471F8, navy #192C58.
BLUE = "#2471F8"
NAVY = "#192C58"
INK_2 = "#475978"
GRID = "#E9EDF5"

# Industry colours, validated all-pairs.
INDUSTRY_COLORS = {
    "General": "#2471F8",
    "Nonprofit": "#C2389E",
    "General & Nonprofit": "#E0712E",
    "Unclassified": "#8391A6",
}


def _tip(text):
    return escape(text, quote=True)


def legend(items):
    """items: list of (label, colour)."""
    return '<div class="vz-legend">' + "".join(
        f'<span><i style="background:{c}"></i>{escape(label)}</span>' for label, c in items
    ) + "</div>"


def _tip_card(title, colour, items, limit=14):
    """Tooltip body: a heading line and an optional bulleted list."""
    shown = items[:limit]
    more = f'<li class="more">+{len(items) - limit} more</li>' if len(items) > limit else ""
    lst = (
        "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in shown) + more + "</ul>" if items else ""
    )
    return f'<b><i style="background:{colour}"></i>{escape(title)}</b>{lst}'


def segmented_rows(rows, keys, colors, scale_max, value_label="", right=None):
    """Horizontal segmented bars, one row per item.

    rows: dicts with "label", "counts" {key: n}, optional "sub", "right" and
    "details" {key: [names]} listed in each segment's hover card.
    """
    scale_max = max(scale_max, 1)
    out = []
    for r in rows:
        total = sum(r["counts"].get(k, 0) for k in keys)
        segs = []
        start = 0.0
        for k in keys:
            n = r["counts"].get(k, 0)
            if not n:
                continue
            share = n / total if total else 0
            width = 100 * n / scale_max
            centre = start + width / 2
            # Keep the hover card inside the chart near either edge.
            align = "l" if centre < 30 else "r" if centre > 70 else "c"
            start += width
            title = f"{r['label']} · {k}: {n} {value_label}".strip() + f" ({share:.0%})"
            card = _tip_card(title, colors[k], list(r.get("details", {}).get(k, [])))
            segs.append(
                f'<span class="vz-seg" tabindex="0" aria-label="{_tip(title)}" '
                f'style="width:{width:.3f}%;background:{colors[k]}">'
                f'<span class="vz-tip {align}" role="tooltip">{card}</span></span>'
            )
        sub = f'<small>{escape(r["sub"])}</small>' if r.get("sub") else ""
        side = r.get("right", right(r) if right else "")
        out.append(
            f'<div class="vz-row"><div class="vz-label" title="{_tip(r["label"])}">{escape(r["label"])}{sub}</div>'
            f'<div class="vz-track">{"".join(segs)}</div><div class="vz-right">{side}</div></div>'
        )
    return '<div class="vz-rows">' + "".join(out) + "</div>"


def bar_list(rows, max_value=None, ranked=False):
    """Compact bar list with the label inside a tinted bar and the value on the right.

    rows: dicts with "label", "value", "display", optional "sub", "tip", "muted".
    """
    max_value = max_value or max((r["value"] for r in rows), default=1) or 1
    out = []
    for i, r in enumerate(rows, 1):
        pct = max(0.0, min(1.0, r["value"] / max_value)) * 100
        cls = "vz-bar muted" if r.get("muted") else "vz-bar"
        badge = f'<span class="vz-rank{" top" if i <= 3 else ""}">{i}</span>' if ranked else ""
        sub = f'<em>{escape(r["sub"])}</em>' if r.get("sub") else ""
        tip = r.get("tip") or f'{r["label"]}: {r["display"]}'
        out.append(
            f'<div class="vz-item" data-tip="{_tip(tip)}">{badge}'
            f'<div class="{cls}"><span class="vz-fill" style="width:{pct:.2f}%"></span>'
            f'<span class="vz-name">{escape(r["label"])}{sub}</span></div>'
            f'<div class="vz-value">{escape(r["display"])}</div></div>'
        )
    return f'<div class="vz-list{" ranked" if ranked else ""}">' + "".join(out) + "</div>"


def product_comparison(counts, capabilities):
    """Rank by the absolute supported count, with the full breakdown available per row."""
    scale = max(int(counts["Supported"].max()), 1)
    rows = []
    for company, row in counts.iterrows():
        supported = int(row["Supported"])
        breakdown = []
        for status, count in row.items():
            names = capabilities.get((company, status), [])
            items = "".join(f"<li>{escape(name)}</li>" for name in names)
            breakdown.append(
                f'<section><h4>{escape(status)} <b>{int(count)}</b></h4>'
                + (f'<ul>{items}</ul>' if items else '') + '</section>'
            )
        rows.append(
            '<details class="product-row"><summary>'
            f'<span class="product-name">{escape(company)}</span>'
            f'<span class="product-track" aria-hidden="true"><i style="width:{100 * supported / scale:.2f}%"></i></span>'
            f'<span class="product-count">{supported}<span class="count-unit"> supported capabilities</span></span>'
            '</summary><div class="product-breakdown">' + "".join(breakdown) + '</div></details>'
        )
    more = ""
    if len(rows) > 6:
        more = (f'<details class="product-more"><summary><span class="when-closed">Show {len(rows) - 6} more products</span>'
                '<span class="when-open">Show fewer products</span></summary>'
                + "".join(rows[6:]) + '</details>')
    return ('<div class="product-chart"><div class="product-columns" aria-hidden="true">'
            '<span>Product</span><span>Supported capabilities</span></div>'
            + "".join(rows[:6]) + more + '</div>')


def card_head(title, caption=""):
    cap = f"<p>{escape(caption)}</p>" if caption else ""
    return f'<div class="vz-head"><h3>{escape(title)}</h3>{cap}</div>'
