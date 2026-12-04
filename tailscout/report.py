"""Report rendering: a Markdown brief and a self-contained HTML dashboard.

Attribution: every surface that shows CoinGecko data carries
"Data by CoinGecko API", per the hackathon rules / attribution guide.
All numbers are copied verbatim from API responses; each row links
to the pool on GeckoTerminal so a reader can verify the source.
"""

from __future__ import annotations

import html

ATTRIBUTION = "Data by CoinGecko API"


def _money(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "-"
    if v >= 1_000_000:
        return f"${v/1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v/1_000:.1f}K"
    return f"${v:,.0f}"


def _row_md(e: dict) -> str:
    v = e["verdict"]
    f = v.facts
    enr = e.get("enrichment") or {}
    mint = enr.get("solana_mint") or {}
    mint_txt = "-"
    if mint:
        mint_txt = (
            f"mint authority {'LIVE' if mint.get('mint_authority_live') else 'renounced'}, "
            f"freeze {'LIVE' if mint.get('freeze_authority_live') else 'renounced'}"
        )
    notes = "; ".join(v.reasons + v.warnings) or "clears all rules"
    extra = []
    if enr.get("gt_score") is not None:
        try:
            extra.append(f"GT score {float(enr['gt_score']):.0f}/100")
        except (TypeError, ValueError):
            pass
    if enr.get("coingecko_listed"):
        extra.append("listed on CoinGecko")
    if extra:
        notes = f"{notes} · " + ", ".join(extra)
    return (
        f"| {e['pool_name']} | {v.status} | {v.score} | {_money(f['reserve_usd'])} | "
        f"{_money(f['fdv_usd'])} | {f['buys']}/{f['sells']} | {mint_txt} | {notes} | "
        f"[source]({e['source_url']}) |"
    )


def render_brief(entries: list[dict], stamp: str) -> str:
    survivors = [e for e in entries if e["verdict"].status in ("PASS", "WATCH")]
    survivors.sort(key=lambda e: e["verdict"].score, reverse=True)
    rejected = [e for e in entries if e["verdict"].status == "REJECT"]
    lines = [
        f"# TailScout brief - {stamp} (UTC)",
        "",
        f"Screened **{len(entries)}** Solana pools (newest launches + trending) from the CoinGecko onchain API: "
        f"**{sum(1 for e in entries if e['verdict'].status == 'PASS')} pass**, "
        f"**{sum(1 for e in entries if e['verdict'].status == 'WATCH')} watch**, "
        f"**{len(rejected)} rejected**. Every figure below comes from a CoinGecko API "
        "response or a Solana RPC read; open the source link to verify it.",
        "",
        "## Survivors (passed the rule screen, best first)",
        "",
        "| Pool | Verdict | Score | Liquidity | FDV | Buys/Sells | Solana mint check | Why | Source |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [_row_md(e) for e in survivors] or ["| - | - | - | - | - | - | - | no pool survived this cycle | - |"]
    lines += [
        "",
        "## Rejected (top reasons)",
        "",
    ]
    for e in rejected[:10]:
        v = e["verdict"]
        lines.append(f"- **{e['pool_name']}** - {'; '.join(v.reasons) or 'rule fail'} ([source]({e['source_url']}))")
    lines += [
        "",
        "---",
        f"{ATTRIBUTION}. On-chain authority checks: Solana mainnet JSON-RPC. "
        "TailScout is a screening aid, not financial advice; a PASS means "
        "'cleared these rules', never 'safe'.",
        "",
    ]
    return "\n".join(lines)


def render_dashboard(entries: list[dict], stamp: str) -> str:
    survivors = [e for e in entries if e["verdict"].status in ("PASS", "WATCH")]
    survivors.sort(key=lambda e: e["verdict"].score, reverse=True)
    rows = []
    for e in survivors:
        v = e["verdict"]
        f = v.facts
        enr = e.get("enrichment") or {}
        mint = enr.get("solana_mint") or {}
        mint_txt = "-"
        if mint:
            mint_txt = (
                f"mint {'LIVE' if mint.get('mint_authority_live') else 'renounced'} / "
                f"freeze {'LIVE' if mint.get('freeze_authority_live') else 'renounced'}"
            )
        notes = html.escape("; ".join(v.reasons + v.warnings) or "clears all rules")
        badge = {"PASS": "#1a7f37", "WATCH": "#b58900"}.get(v.status, "#666")
        rows.append(
            "<tr>"
            f"<td>{html.escape(e['pool_name'] or '-')}</td>"
            f"<td><span style='background:{badge};color:#fff;padding:2px 8px;border-radius:8px'>{v.status}</span></td>"
            f"<td>{v.score}</td><td>{_money(f['reserve_usd'])}</td><td>{_money(f['fdv_usd'])}</td>"
            f"<td>{f['buys']}/{f['sells']}</td><td>{mint_txt}</td><td>{notes}</td>"
            f"<td><a href='{e['source_url']}'>verify</a></td></tr>"
        )
    body = "\n".join(rows) or "<tr><td colspan='9'>No pool survived this cycle.</td></tr>"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>TailScout dashboard - {stamp}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem;background:#0b0e14;color:#e6e6e6}}
table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #2a2f3a;padding:6px 8px;text-align:left;font-size:14px}}
th{{background:#151a24}}a{{color:#7aa2ff}}footer{{margin-top:1.5rem;color:#9aa4b2;font-size:13px}}
</style></head><body>
<h1>🐾 TailScout - Solana new-pool scout</h1>
<p>Cycle {stamp} (UTC). Screened {len(entries)} Solana pools (newest launches + trending); {len(survivors)} survived the rule screen.
Every number is copied from a CoinGecko API response or a Solana RPC read - follow "verify" to check the source.</p>
<table><tr><th>Pool</th><th>Verdict</th><th>Score</th><th>Liquidity</th><th>FDV</th><th>Buys/Sells</th><th>Solana mint check</th><th>Why</th><th>Source</th></tr>
{body}
</table>
<footer>{ATTRIBUTION} · On-chain authority checks via Solana mainnet JSON-RPC · Screening aid, not financial advice.</footer>
</body></html>"""
