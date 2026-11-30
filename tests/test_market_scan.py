import unittest
from unittest.mock import patch

import market_scan as market
from profiles import canonical_cards


class MarketScanTest(unittest.TestCase):
    def test_change_after_outage_uses_last_readable_observation(self):
        item = ("Sample", {"url": "https://example.com/release", "label": "SDK"})
        previous = {}
        with patch.object(
            market, "observe", side_effect=["1.0", OSError(), "2.0", "2.0"]
        ):
            rows = []
            for t in range(1, 5):
                row = market.observation(item, previous, t)
                previous[row["url"]] = row
                rows.append(row)
        self.assertEqual(
            [r["status"] for r in rows],
            ["Baseline", "Unavailable", "Changed", "Unchanged"],
        )
        self.assertEqual((rows[1]["observed"], rows[1]["text"]), (1, "1.0"))
        self.assertEqual(rows[-1]["changed"], 3)

    def test_discovery_keeps_first_seen_and_survives_directory_outages(self):
        results = [
            ("Example", "Marketing analytics", "https://example.com"),
            ("EXAMPLE", "Data pipelines", "https://example.com"),
            ("Listed", "Data integration", "https://listed.example"),
        ]
        with patch.object(market, "feeds", return_value={}), patch.object(
            market, "supplied", return_value={"listed": {}}
        ), patch.object(market.time, "time", side_effect=[10, 20, 30]), patch.object(
            market,
            "directory_entries",
            side_effect=[results, results, [], results, OSError(), []],
        ):
            initial = market.scan({})
            second = market.scan(initial)
            third = market.scan(second)
        self.assertEqual(len(third["candidates"]), 1)
        lead = third["candidates"][0]
        self.assertEqual((lead["first_seen"], lead["last_seen"]), (10, 20))
        self.assertEqual(set(third["directories"].values()), {"Unavailable"})

    def test_only_reviewed_additions_with_assessments_enter_comparisons(self):
        card = {
            "name": "Example",
            "origin": "Added company",
            "features": [["ETL", "Documented", ""]],
        }
        empty = {"name": "Lead", "origin": "Added company", "features": []}
        self.assertEqual(canonical_cards({"example": card, "lead": empty}), [card])
