"""TailScout CLI.

Usage:
  python3 -m tailscout run [--pages 2] [--top 8] [--out out] [--config config.json]
  python3 -m tailscout watch [--interval 600] [--cycles 3] ...
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import run_cycle, run_watch
from .coingecko import CoinGeckoClient
from .rules import Rules


def _load_rules(path: str | None) -> Rules:
    if not path:
        return Rules()
    return Rules.from_dict(json.loads(Path(path).read_text()))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tailscout", description="Solana new-pool scout & due-diligence agent (Data by CoinGecko API)")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("run", "watch"):
        sp = sub.add_parser(name)
        sp.add_argument("--pages", type=int, default=2, help="pages of new pools to scan (20 pools/page)")
        sp.add_argument("--trending-pages", type=int, default=1, help="pages of trending pools to scan too")
        sp.add_argument("--top", type=int, default=8, help="how many survivors to enrich per cycle")
        sp.add_argument("--out", default="out", help="output directory")
        sp.add_argument("--config", default=None, help="JSON file with rule overrides")
        sp.add_argument("--network", default="solana")
    sub.choices["watch"].add_argument("--interval", type=int, default=600)
    sub.choices["watch"].add_argument("--cycles", type=int, default=0, help="0 = run forever")

    args = p.parse_args(argv)
    rules = _load_rules(args.config)

    if args.cmd == "run":
        client = CoinGeckoClient()
        summary = run_cycle(client, rules, pages=args.pages, trending_pages=args.trending_pages, enrich_top=args.top, out_dir=args.out, network=args.network)
        print(json.dumps(summary, indent=2))
        return 0
    run_watch(
        interval=args.interval,
        cycles=args.cycles,
        rules=rules,
        pages=args.pages,
        trending_pages=args.trending_pages,
        enrich_top=args.top,
        out_dir=args.out,
        network=args.network,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
