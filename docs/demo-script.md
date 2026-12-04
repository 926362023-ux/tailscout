# TailScout — 3-minute demo script & screenshot checklist

## Demo video script (target ≤ 3:00, YouTube/Loom/X, public link)

| Time | Shot | Narration points |
|---|---|---|
| 0:00–0:20 | Terminal, repo open | "New Solana pools launch every minute; most are rugs or dust. TailScout is an agent that screens them all and only surfaces the ones that clear transparent rules." |
| 0:20–0:50 | `python3 -m tailscout run` live | "One command, no installs. It pulls the newest Solana pools from the CoinGecko Onchain API — that's the monitor step." |
| 0:50–1:30 | `out/decisions.jsonl` + brief rejects section | "Every pool gets a decision-log entry. These were rejected: $2k liquidity, 7 transactions, 15% buy ratio — exit flow. Every reason is a number from the API." |
| 1:30–2:20 | Brief survivors table | "Survivors get researched: GT score and CoinGecko listing from CoinGecko, and — the Solana step — the agent reads the token mint on mainnet. This $1.3M pool looked fine until the check showed its mint authority still live. Demoted to WATCH automatically." |
| 2:20–2:45 | Dashboard HTML | "Same data as a shareable dashboard. Every row links back to the source pool. Data by CoinGecko API." |
| 2:45–3:00 | `watch` mode + rules config | "It runs on a loop with your own thresholds. A PASS means 'cleared these rules' — a screening aid, not financial advice." |

## Screenshots needed for the README / submission (2–4)

1. `docs/screenshot-dashboard.png` — the HTML dashboard from a real run
   (open `out/latest-dashboard.html` in a browser, full-width shot of the
   survivors table incl. the attribution footer).
2. `docs/screenshot-brief.png` — the Markdown brief rendered (GitHub preview
   or editor), survivors table visible.
3. `docs/screenshot-terminal.png` — terminal running
   `python3 -m tailscout run` with the JSON summary (screened / PASS /
   WATCH / REJECT counts).
4. `docs/screenshot-decision-log.png` (optional) — a few lines of
   `out/decisions.jsonl`, ideally the live-mint-authority demotion entry.

Reference copies of a real run's outputs live in `examples/sample-output/`
(`brief.md`, `dashboard.html`) so screenshots can be reproduced even if
live API conditions change.
