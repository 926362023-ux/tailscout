"""Screening rules for fresh Solana pools.

Pure functions over the pool attributes returned by the CoinGecko
onchain API, so they can be unit-tested offline against fixtures.

Verdicts:
  * PASS   - clears every hard rule, no serious warnings.
  * WATCH  - clears hard rules but carries warnings (needs a human /
             a second look before anyone acts).
  * REJECT - fails at least one hard rule.

Every verdict comes with human-readable reasons, and every reason is
tied to a number that came from the API response - the agent never
invents figures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def _f(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class Rules:
    min_reserve_usd: float = 10_000.0      # hard: thinner than this is untradeable / rug-prone
    min_window_txns: int = 40              # hard: buys+sells in the activity window
    min_buy_ratio: float = 0.22            # hard: below = everyone is exiting
    max_buy_ratio: float = 0.92            # hard: above = likely wash / single-sided bot flow
    max_fdv_usd: float = 25_000_000.0      # hard: absurd FDV for a minutes-old pool
    max_age_hours: float = 24.0            # hard: this is a *new* pool scout
    min_age_minutes: float = 3.0           # warn: younger than this is pure noise
    max_abs_h1_change_pct: float = 400.0   # warn: blow-off top already happened
    min_unique_buyers: int = 15            # warn: too few distinct buyers

    @classmethod
    def from_dict(cls, d: dict | None) -> "Rules":
        if not d:
            return cls()
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class Verdict:
    status: str  # PASS | WATCH | REJECT
    score: int   # 0..100
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    facts: dict = field(default_factory=dict)


def pool_age_minutes(pool: dict, now: datetime | None = None) -> float | None:
    raw = pool.get("attributes", {}).get("pool_created_at")
    if not raw:
        return None
    try:
        created = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - created).total_seconds() / 60.0)


def activity_window(pool: dict, age_min: float | None) -> tuple[str, dict]:
    """Pick the transaction bucket that fits the pool's age."""
    tx = pool.get("attributes", {}).get("transactions", {}) or {}
    if age_min is not None and age_min < 60 and tx.get("h1") is not None:
        # very young pool: the h1 bucket is mostly its whole life so far
        return "h1", tx.get("h1") or {}
    if tx.get("h24"):
        return "h24", tx["h24"]
    return "h1", tx.get("h1") or {}


def screen_pool(pool: dict, rules: Rules | None = None, now: datetime | None = None) -> Verdict:
    rules = rules or Rules()
    a = pool.get("attributes", {})
    age = pool_age_minutes(pool, now)
    window_name, tx = activity_window(pool, age)
    buys = int(tx.get("buys") or 0)
    sells = int(tx.get("sells") or 0)
    buyers = int(tx.get("buyers") or 0)
    total_tx = buys + sells
    buy_ratio = (buys / total_tx) if total_tx else 0.0

    reserve = _f(a.get("reserve_in_usd"))
    fdv = _f(a.get("fdv_usd"))
    vol = a.get("volume_usd", {}) or {}
    vol_window = _f(vol.get("h24")) if window_name == "h24" else _f(vol.get("h1"))
    chg = a.get("price_change_percentage", {}) or {}
    h1_change = _f(chg.get("h1"))

    facts = {
        "reserve_usd": round(reserve, 2),
        "fdv_usd": round(fdv, 2),
        "age_minutes": round(age, 1) if age is not None else None,
        "window": window_name,
        "buys": buys,
        "sells": sells,
        "buyers": buyers,
        "buy_ratio": round(buy_ratio, 3),
        "volume_window_usd": round(vol_window, 2),
        "price_change_h1_pct": h1_change,
    }

    hard: list[str] = []
    warn: list[str] = []
    score = 100

    if reserve < rules.min_reserve_usd:
        hard.append(f"liquidity ${reserve:,.0f} below ${rules.min_reserve_usd:,.0f} floor")
        score -= 45
    if age is not None and age > rules.max_age_hours * 60:
        hard.append(f"pool age {age/60:.1f}h exceeds {rules.max_age_hours:.0f}h new-pool window")
        score -= 30
    if total_tx < rules.min_window_txns:
        hard.append(f"only {total_tx} txns in {window_name} (min {rules.min_window_txns})")
        score -= 35
    if total_tx and buy_ratio < rules.min_buy_ratio:
        hard.append(f"buy ratio {buy_ratio:.0%} - heavy exit flow")
        score -= 30
    if total_tx and buy_ratio > rules.max_buy_ratio:
        hard.append(f"buy ratio {buy_ratio:.0%} - one-sided flow, wash-trade risk")
        score -= 25
    if fdv > rules.max_fdv_usd:
        hard.append(f"FDV ${fdv:,.0f} above ${rules.max_fdv_usd:,.0f} sanity cap")
        score -= 25
    if fdv and reserve and fdv < reserve:
        hard.append("FDV below liquidity - broken or manipulated pricing")
        score -= 40

    if age is not None and age < rules.min_age_minutes:
        warn.append(f"pool is {age:.0f} minutes old - too young to judge")
        score -= 10
    if abs(h1_change) > rules.max_abs_h1_change_pct:
        warn.append(f"h1 price change {h1_change:+.0f}% - blow-off / dump already in progress")
        score -= 15
    if buyers and buyers < rules.min_unique_buyers:
        warn.append(f"only {buyers} distinct buyers in {window_name}")
        score -= 10
    if vol_window and reserve and vol_window / reserve > 20:
        warn.append(f"volume/liquidity {vol_window/reserve:.0f}x - churn looks inorganic")
        score -= 10

    score = max(0, min(100, score))
    if hard:
        return Verdict("REJECT", score, hard, warn, facts)
    if warn:
        return Verdict("WATCH", score, [], warn, facts)
    return Verdict("PASS", score, [], [], facts)


def apply_onchain_flags(verdict: Verdict, mint: dict | None) -> Verdict:
    """Fold Solana mint-authority results into a verdict.

    A live mint authority on a minutes-old memecoin is a classic rug
    lever, so it demotes PASS -> WATCH and is always surfaced."""
    if mint is None:
        verdict.warnings.append("Solana mint check unavailable (RPC) - authority status unknown")
        return verdict
    if mint.get("mint_authority_live"):
        verdict.warnings.append("MINT AUTHORITY STILL LIVE on Solana - issuer can print new supply")
        verdict.score = max(0, verdict.score - 20)
        if verdict.status == "PASS":
            verdict.status = "WATCH"
    if mint.get("freeze_authority_live"):
        verdict.warnings.append("FREEZE AUTHORITY STILL LIVE on Solana - issuer can freeze wallets")
        verdict.score = max(0, verdict.score - 15)
        if verdict.status == "PASS":
            verdict.status = "WATCH"
    return verdict
