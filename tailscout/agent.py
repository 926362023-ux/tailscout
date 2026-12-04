"""TailScout agent pipeline: monitor -> screen -> research -> report.

The agent loop, each cycle:
  1. MONITOR  - pull the newest Solana pools from the CoinGecko
                onchain API.
  2. SCREEN   - run every pool through the rule set (rules.py). Every
                pool gets a decision-log entry, pass or fail.
  3. RESEARCH - for the best-scoring survivors, enrich with CoinGecko
                token info + market data and verify mint/freeze
                authority directly on Solana.
  4. REPORT   - write a Markdown brief and a static HTML dashboard.
                Every figure in both is copied from an API response
                and linked back to its source.
"""

from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from . import report as report_mod
from .coingecko import CoinGeckoClient
from .rules import Rules, Verdict, apply_onchain_flags, screen_pool
from .solana_rpc import mint_authorities


def _token_address(pool: dict, side: str = "base_token") -> str | None:
    rel = pool.get("relationships", {}).get(side, {}).get("data", {})
    rid = rel.get("id") or ""
    # GeckoTerminal ids look like "solana_<address>"
    return rid.split("_", 1)[1] if "_" in rid else None


def _dex(pool: dict) -> str | None:
    rel = pool.get("relationships", {}).get("dex", {}).get("data", {})
    return rel.get("id")


def run_cycle(
    client: CoinGeckoClient,
    rules: Rules,
    pages: int = 2,
    trending_pages: int = 1,
    enrich_top: int = 8,
    out_dir: str | Path = "out",
    network: str = "solana",
) -> dict:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    # 1. MONITOR ------------------------------------------------------
    # Brand-new pools are the scout's beat, but a snapshot of pools that
    # are 2 minutes old almost never clears a liquidity floor, so the
    # cycle also scans the trending list (still young, slightly more
    # established) - that is where most enrichable survivors come from.
    pools: list[dict] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        payload = client.new_pools(network=network, page=page)
        for pool in payload.get("data", []):
            addr = pool.get("attributes", {}).get("address")
            if addr and addr not in seen:
                seen.add(addr)
                pool["_origin"] = "new"
                pools.append(pool)
    for page in range(1, trending_pages + 1):
        payload = client.trending_pools(network=network, page=page)
        for pool in payload.get("data", []):
            addr = pool.get("attributes", {}).get("address")
            if addr and addr not in seen:
                seen.add(addr)
                pool["_origin"] = "trending"
                pools.append(pool)

    # 2. SCREEN -------------------------------------------------------
    # The 24h age cap is a *new-pool* rule; trending pools may be older,
    # so they are screened with the age cap effectively lifted.
    trending_rules = replace(rules, max_age_hours=24 * 365)
    entries: list[dict] = []
    for pool in pools:
        a = pool.get("attributes", {})
        verdict: Verdict = screen_pool(pool, rules if pool.get("_origin") == "new" else trending_rules)
        entries.append(
            {
                "pool": pool,
                "pool_address": a.get("address"),
                "pool_name": a.get("name"),
                "origin": pool.get("_origin", "new"),
                "dex": _dex(pool),
                "base_token": _token_address(pool, "base_token"),
                "quote_token": _token_address(pool, "quote_token"),
                "verdict": verdict,
                "enrichment": None,
                "source_url": f"https://www.geckoterminal.com/{network}/pools/{a.get('address')}",
            }
        )

    # 3. RESEARCH (top survivors only, to respect free rate limits) ---
    survivors = [e for e in entries if e["verdict"].status in ("PASS", "WATCH")]
    survivors.sort(key=lambda e: e["verdict"].score, reverse=True)
    for entry in survivors[:enrich_top]:
        token = entry["base_token"]
        enrich: dict = {}
        if token:
            info = client.token_info(token, network=network)
            if info:
                attrs = info.get("data", {}).get("attributes", {}) or {}
                enrich["gt_score"] = attrs.get("gt_score")
                enrich["name"] = attrs.get("name")
                enrich["symbol"] = attrs.get("symbol")
                enrich["websites"] = attrs.get("websites") or []
                enrich["description"] = (attrs.get("description") or "")[:400]
            cg = client.contract_market(token, platform=network)
            if cg:
                md = cg.get("market_data", {}) or {}
                enrich["coingecko_listed"] = True
                enrich["cg_market_cap_usd"] = (md.get("market_cap") or {}).get("usd")
                enrich["cg_categories"] = cg.get("categories") or []
            else:
                enrich["coingecko_listed"] = False
            mint = mint_authorities(token)
            enrich["solana_mint"] = mint
            entry["verdict"] = apply_onchain_flags(entry["verdict"], mint)
        entry["enrichment"] = enrich

    # decision log: every screened pool, append-only JSONL ------------
    log_path = out_dir / "decisions.jsonl"
    with log_path.open("a") as fh:
        for e in entries:
            v = e["verdict"]
            fh.write(
                json.dumps(
                    {
                        "ts": stamp,
                        "pool": e["pool_address"],
                        "name": e["pool_name"],
                        "origin": e.get("origin", "new"),
                        "token": e["base_token"],
                        "status": v.status,
                        "score": v.score,
                        "reasons": v.reasons,
                        "warnings": v.warnings,
                        "facts": v.facts,
                        "source": e["source_url"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

    # 4. REPORT --------------------------------------------------------
    brief_path = out_dir / f"brief-{stamp}.md"
    dash_path = out_dir / f"dashboard-{stamp}.html"
    brief_path.write_text(report_mod.render_brief(entries, stamp), encoding="utf-8")
    dash_path.write_text(report_mod.render_dashboard(entries, stamp), encoding="utf-8")
    (out_dir / "latest-brief.md").write_text(report_mod.render_brief(entries, stamp), encoding="utf-8")
    (out_dir / "latest-dashboard.html").write_text(report_mod.render_dashboard(entries, stamp), encoding="utf-8")

    counts = {"PASS": 0, "WATCH": 0, "REJECT": 0}
    for e in entries:
        counts[e["verdict"].status] += 1
    return {
        "stamp": stamp,
        "screened": len(entries),
        "counts": counts,
        "brief": str(brief_path),
        "dashboard": str(dash_path),
        "log": str(log_path),
    }


def run_watch(interval: int = 600, cycles: int = 0, **kwargs) -> None:
    client = CoinGeckoClient()
    rules = kwargs.pop("rules")
    done = 0
    while True:
        summary = run_cycle(client, rules, **kwargs)
        print(f"[{summary['stamp']}] screened={summary['screened']} {summary['counts']}")
        done += 1
        if cycles and done >= cycles:
            return
        time.sleep(interval)
