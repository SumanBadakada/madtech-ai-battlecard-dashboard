"""Collect public product signals and candidate leads into a portable snapshot."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.client import HTTPException
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from battlecards import directory_entries, excluded, identity, supplied, valid_link
from product_monitor import feeds, observe

PROVIDERS = ("Integration directory", "YC directory")
TOPICS = {
    "Data integration": r"\b(?:iPaaS|ETL|ELT|reverse ETL|data (?:integration|ingestion|pipelines?|connectors?|movement))\b",
    "Marketing analytics": r"\b(?:marketing (?:analytics|attribution|mix model\w*|measurement)|customer data platform)\b",
}
SNAPSHOT_URL = "https://raw.githubusercontent.com/SumanBadakada/madtech-ai-battlecard-dashboard/market-data/snapshot.json"


def observation(item, previous, timestamp):
    company, feed = item
    prior = previous.get(feed["url"], {})
    row = {k: prior[k] for k in ("text", "observed", "changed") if k in prior}
    row.update(company=company, label=feed["label"], url=feed["url"], checked=timestamp)
    try:
        excerpt = observe(feed)
    except (OSError, ValueError, LookupError, HTTPException) as error:
        row.update(
            status="Unavailable",
            error=(
                f"HTTP {error.code}"
                if isinstance(error, HTTPError)
                else "Source could not be read"
            ),
        )
    else:
        status = "Baseline" if "text" not in prior else "Unchanged"
        if "text" in prior and prior["text"] != excerpt:
            status = "Changed"
            row["changed"] = timestamp
        row.update(text=excerpt, observed=timestamp, status=status)
    return row


def scan(previous):
    timestamp = int(time.time())
    old_rows = {r["url"]: r for r in previous.get("sources", [])}
    items = [(name, feed) for name, sources in feeds().items() for feed in sources]
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(
            pool.map(
                partial(observation, previous=old_rows, timestamp=timestamp), items
            )
        )

    candidates = {identity(r["name"]): r.copy() for r in previous.get("candidates", [])}
    directories = {}
    # Excluded companies count as known so the scan never re-proposes them.
    known = set(supplied()) | excluded()
    for provider in PROVIDERS:
        try:
            entries = directory_entries(provider)
            if not entries:
                raise ValueError("Empty directory")
        except (OSError, ValueError, LookupError, HTTPException):
            directories[provider] = "Unavailable"
            continue
        directories[provider] = "Checked"
        for name, description, url in entries:
            topic = next(
                (
                    label
                    for label, pattern in TOPICS.items()
                    if re.search(pattern, description, re.I)
                ),
                None,
            )
            if not topic and provider == "Integration directory":
                topic = "Listed in the ETL cloud services directory"
            key = identity(name)
            if not topic or not key or key in known or not valid_link(url):
                continue
            first = candidates.get(key, {}).get("first_seen", timestamp)
            candidates[key] = dict(
                name=name,
                description=description[:1500],
                url=url,
                provider=provider,
                reason=topic,
                first_seen=first,
                last_seen=timestamp,
            )
    return dict(
        version=1,
        checked=timestamp,
        sources=rows,
        directories=directories,
        candidates=sorted(
            (r for k, r in candidates.items() if k not in known),
            key=lambda r: (-r["first_seen"], r["name"].casefold()),
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    path = parser.parse_args().snapshot
    previous = json.loads(path.read_text()) if path.exists() else {}
    result = scan(previous)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)
    print(
        f"{sum(r['status'] != 'Unavailable' for r in result['sources'])}/{len(result['sources'])} readable sources; "
        f"{len(result['candidates'])} candidates; directories {result['directories']}"
    )
