"""Offline tests: screening rules + report rendering against fixtures.

Run:  python3 -m unittest discover -s tests -v
No network needed.
"""

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tailscout.report import render_brief, render_dashboard  # noqa: E402
from tailscout.rules import Rules, apply_onchain_flags, screen_pool  # noqa: E402

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "sample_pools.json").read_text())
NOW = datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc)  # pools are 40-90 min old


def _pool(name):
    return next(p for p in FIXTURE["pools"] if p["attributes"]["name"].startswith(name))


class TestScreening(unittest.TestCase):
    def test_healthy_pool_passes(self):
        v = screen_pool(_pool("GOOD"), Rules(), now=NOW)
        self.assertEqual(v.status, "PASS", v.reasons + v.warnings)
        self.assertGreaterEqual(v.score, 90)
        self.assertEqual(v.facts["buys"], 900)  # h24 window for a 60-min-old pool

    def test_thin_pool_rejected(self):
        v = screen_pool(_pool("DUST"), Rules(), now=NOW)
        self.assertEqual(v.status, "REJECT")
        self.assertTrue(any("liquidity" in r for r in v.reasons))

    def test_pumped_pool_watched_not_passed(self):
        v = screen_pool(_pool("MOON"), Rules(), now=NOW)
        self.assertEqual(v.status, "WATCH")
        self.assertTrue(any("blow-off" in w for w in v.warnings))

    def test_live_mint_authority_demotes_pass(self):
        v = screen_pool(_pool("GOOD"), Rules(), now=NOW)
        v = apply_onchain_flags(v, {"mint_authority_live": True, "freeze_authority_live": False})
        self.assertEqual(v.status, "WATCH")
        self.assertTrue(any("MINT AUTHORITY" in w for w in v.warnings))

    def test_renounced_authorities_keep_pass(self):
        v = screen_pool(_pool("GOOD"), Rules(), now=NOW)
        v = apply_onchain_flags(v, {"mint_authority_live": False, "freeze_authority_live": False})
        self.assertEqual(v.status, "PASS")


class TestReports(unittest.TestCase):
    def _entries(self):
        entries = []
        for p in FIXTURE["pools"]:
            v = screen_pool(p, Rules(), now=NOW)
            a = p["attributes"]
            entries.append(
                {
                    "pool": p,
                    "pool_address": a["address"],
                    "pool_name": a["name"],
                    "dex": "raydium",
                    "base_token": "TOKEN",
                    "quote_token": "SOL",
                    "verdict": v,
                    "enrichment": None,
                    "source_url": f"https://www.geckoterminal.com/solana/pools/{a['address']}",
                }
            )
        return entries

    def test_brief_has_attribution_and_verdicts(self):
        md = render_brief(self._entries(), "20261204T060000Z")
        self.assertIn("Data by CoinGecko API", md)
        self.assertIn("GOOD / SOL", md)

    def test_dashboard_has_attribution(self):
        page = render_dashboard(self._entries(), "20261204T060000Z")
        self.assertIn("Data by CoinGecko API", page)
        self.assertIn("PASS", page)


if __name__ == "__main__":
    unittest.main()
