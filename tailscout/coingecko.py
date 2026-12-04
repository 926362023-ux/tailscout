"""Minimal CoinGecko API client (stdlib only).

Uses two free surfaces of the CoinGecko API:
  * Onchain API (GeckoTerminal): https://api.geckoterminal.com/api/v2
    - no key required, covers Solana pools / tokens (the "long tail").
  * CoinGecko market API: https://api.coingecko.com/api/v3
    - works keyless at low rate limits; a free Demo key raises them.

An optional key can be supplied via env COINGECKO_API_KEY
(+ COINGECKO_API_PLAN=demo|pro). Keys are read from the environment
only and are never written to disk or logs.

Responses are cached on disk (``.cache/``) with a TTL so repeated runs
and judge re-runs stay well inside free rate limits. HTTP 429 responses
are retried with exponential backoff.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

GT_BASE = "https://api.geckoterminal.com/api/v2"
CG_BASE = "https://api.coingecko.com/api/v3"
CG_PRO_BASE = "https://pro-api.coingecko.com/api/v3"

USER_AGENT = "TailScout/0.1 (+hackathon; data by CoinGecko API)"


class ApiError(RuntimeError):
    pass


class CoinGeckoClient:
    def __init__(self, cache_dir: str | Path = ".cache", cache_ttl: int = 300):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl = cache_ttl
        self.key = os.environ.get("COINGECKO_API_KEY", "").strip()
        self.plan = os.environ.get("COINGECKO_API_PLAN", "demo").strip().lower()

    # -- low level -----------------------------------------------------
    def _headers(self, pro: bool) -> dict:
        h = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if self.key:
            if pro and self.plan == "pro":
                h["x-cg-pro-api-key"] = self.key
            elif not pro:
                h["x-cg-demo-api-key"] = self.key
        return h

    def _get(self, url: str, pro: bool = False, ttl: int | None = None) -> dict:
        ttl = self.cache_ttl if ttl is None else ttl
        cache_file = self.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        if ttl > 0 and cache_file.exists() and time.time() - cache_file.stat().st_mtime < ttl:
            return json.loads(cache_file.read_text())

        last_err: Exception | None = None
        for attempt in range(4):
            req = urllib.request.Request(url, headers=self._headers(pro))
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                if ttl > 0:
                    cache_file.write_text(json.dumps(payload))
                return payload
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 429:
                    time.sleep(2 ** attempt * 2)
                    continue
                if e.code in (401, 403, 404):
                    raise ApiError(f"HTTP {e.code} for {url}") from e
                time.sleep(2 ** attempt)
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, json.JSONDecodeError) as e:
                last_err = e
                time.sleep(2 ** attempt)
        raise ApiError(f"failed after retries: {url} ({last_err})")

    # -- Onchain API (GeckoTerminal surface of CoinGecko API) ----------
    def new_pools(self, network: str = "solana", page: int = 1) -> dict:
        return self._get(f"{GT_BASE}/networks/{network}/new_pools?page={page}")

    def trending_pools(self, network: str = "solana", page: int = 1) -> dict:
        return self._get(f"{GT_BASE}/networks/{network}/trending_pools?page={page}")

    def token_info(self, token_address: str, network: str = "solana") -> dict | None:
        """GT token info (GT score, websites, description). None if unavailable."""
        try:
            return self._get(f"{GT_BASE}/networks/{network}/tokens/{token_address}/info", ttl=3600)
        except ApiError:
            return None

    def token_pools(self, token_address: str, network: str = "solana") -> dict | None:
        try:
            return self._get(f"{GT_BASE}/networks/{network}/tokens/{token_address}/pools?page=1")
        except ApiError:
            return None

    # -- CoinGecko market API ------------------------------------------
    def contract_market(self, contract_address: str, platform: str = "solana") -> dict | None:
        """Full coin data for a token contract (market data, categories,
        community links). None when the token is not listed on CoinGecko."""
        base = CG_PRO_BASE if (self.key and self.plan == "pro") else CG_BASE
        try:
            return self._get(
                f"{base}/coins/{platform}/contract/{contract_address}"
                "?localization=false&tickers=false&community_data=false&developer_data=false",
                pro=bool(self.key and self.plan == "pro"),
                ttl=3600,
            )
        except ApiError:
            return None

    def simple_price(self, ids: list[str]) -> dict | None:
        try:
            q = ",".join(ids)
            return self._get(f"{CG_BASE}/simple/price?ids={q}&vs_currencies=usd&include_24hr_change=true")
        except ApiError:
            return None
