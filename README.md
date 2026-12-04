# TailScout 🐾 — Solana New-Pool Scout & Due-Diligence Agent

**Track: AI Agents** · Long Tail: a CoinGecko API Hackathon on Solana (Superteam × CoinGecko API)

TailScout is an autonomous screening agent for the riskiest corner of Solana:
the firehose of brand-new DEX pools. Every few minutes a cycle runs:

1. **Monitor** — pull the newest Solana pools (plus the trending list) from the
   **CoinGecko Onchain API**.
2. **Screen** — run every pool through a transparent rule set (liquidity floor,
   transaction activity, buy/sell balance, FDV sanity, volume/liquidity churn).
   Every pool — pass or fail — is written to an append-only **decision log**
   with its reasons.
3. **Research** — for the best survivors, enrich with CoinGecko token info
   (GT score) and CoinGecko market data, and **verify mint & freeze authority
   directly on Solana** via JSON-RPC. A live mint authority (the issuer can
   still print supply) demotes a token automatically.
4. **Report** — publish a Markdown brief and a static HTML dashboard in which
   **every figure is copied from an API response and linked to its source**.
   The agent never invents a number.

A PASS means "cleared these rules", never "safe". TailScout is a screening
aid, not financial advice.

![dashboard](docs/shots/dashboard.png)
![brief](docs/shots/brief.png)
![terminal](docs/shots/terminal.png)

## Quick start

No installs. Python 3.10+ standard library only.

```bash
git clone <this repo> && cd longtail

# one screening cycle (2 pages of new pools + 1 page trending, enrich top 8)
python3 -m tailscout run --out out

# open the outputs
cat out/latest-brief.md          # Markdown brief
open out/latest-dashboard.html   # dashboard (or xdg-open)
cat out/decisions.jsonl          # full decision log, one JSON per pool

# continuous monitoring: a cycle every 10 minutes
python3 -m tailscout watch --interval 600 --out out

# offline tests (fixtures, no network)
python3 -m unittest discover -s tests -v
```

Optional configuration:

```bash
cp .env.example .env   # then export the vars, or edit config
cp config.example.json config.json
python3 -m tailscout run --config config.json
```

Environment variables (see `.env.example`):

| Variable | Purpose |
|---|---|
| `COINGECKO_API_KEY` | Optional. A free CoinGecko **Demo** key raises rate limits; the complimentary hackathon **Analyst** key works too. Keyless mode uses the free public surfaces. Never commit a key. |
| `COINGECKO_API_PLAN` | `demo` (default) or `pro` — selects the key header/host. |
| `SOLANA_RPC_URL` | Optional. Defaults to the public mainnet RPC. |

## How CoinGecko API is used

CoinGecko data is the core of every step:

| Step | Endpoint | What it drives |
|---|---|---|
| Monitor | Onchain API `GET /networks/solana/new_pools` | the candidate firehose |
| Monitor | Onchain API `GET /networks/solana/trending_pools` | slightly older, enrichable survivors |
| Screen | pool attributes (reserve, FDV, txns, price change) from the same responses | every rule verdict and score |
| Research | Onchain API `GET /networks/solana/tokens/{address}/info` | GT score, project websites, description |
| Research | CoinGecko API `GET /coins/solana/contract/{address}` | listing status, market cap, categories |

Responses are cached on disk (`.cache/`, TTL-based) and 429s are retried with
backoff, so the agent stays inside free-tier limits. All displayed data is
attributed: **Data by CoinGecko API** (footer of the brief and dashboard).

## How Solana is used

- **On-chain data via CoinGecko**: all pool/token data is Solana mainnet data
  (network `solana`, Raydium / Pump.fun / Meteora pools and SPL tokens).
- **Direct Solana reads**: for each enriched token the agent calls Solana
  mainnet JSON-RPC `getAccountInfo` on the token mint and parses
  `mintAuthority` / `freezeAuthority`. Findings change verdicts: a live mint
  or freeze authority demotes PASS → WATCH and is flagged in the report.
  In the sample run in `examples/sample-output/` this check caught a
  $1.3M-liquidity pool whose mint authority was still live.

## Rules (defaults, all configurable)

Hard rejects: liquidity < $10k · fewer than 40 txns in the activity window ·
buy ratio < 22% (exit flow) or > 92% (one-sided/wash risk) · FDV > $25M ·
FDV below liquidity · (new pools only) age > 24h.
Warnings: pool < 3 minutes old · |1h price change| > 400% · fewer than 15
distinct buyers · volume/liquidity > 20× (inorganic churn) · live mint/freeze
authority on Solana.

## Project layout

```
tailscout/
  coingecko.py    CoinGecko API client (onchain + market), cache + backoff
  solana_rpc.py   Solana mint/freeze authority checks
  rules.py        pure screening rules (unit-tested offline)
  agent.py        monitor -> screen -> research -> report pipeline
  report.py       Markdown brief + HTML dashboard rendering
  __main__.py     CLI: run | watch
tests/            offline unit tests + fixtures
examples/         sample brief + dashboard from a real run
docs/             demo script and screenshots
```

## Built during the hackathon

Built from scratch during the Long Tail build window (1–15 Dec 2026).
Sample output in `examples/sample-output/` is from a real run on
2026-12-04: 53 pools screened → 9 PASS / 8 WATCH / 36 REJECT.

## Demo

See `docs/demo-script.md` for the 3-minute demo walkthrough.
Demo video: _(link to be added before submission)_

## License

MIT
