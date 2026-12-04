"""Solana on-chain checks via the public JSON-RPC endpoint.

The one check that matters most for fresh Solana memecoins: is the
mint authority (can print more supply) or freeze authority (can freeze
your wallet) still live? TailScout reads the mint account directly
from Solana mainnet and reports the answer. Failures degrade to
``None`` ("unknown") rather than blocking the pipeline.
"""

from __future__ import annotations

import http.client
import json
import os
import urllib.error
import urllib.request

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"


def _rpc(method: str, params: list, timeout: int = 12) -> dict | None:
    url = os.environ.get("SOLANA_RPC_URL", DEFAULT_RPC)
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", "User-Agent": "TailScout/0.1"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException, json.JSONDecodeError):
        return None


def mint_authorities(token_address: str) -> dict | None:
    """Return mint/freeze authority status for an SPL token mint.

    Result keys: mint_authority_live (bool), freeze_authority_live (bool),
    supply (str), decimals (int). ``None`` when the account cannot be
    read or is not a parsed mint (e.g. Token-2022 variants we cannot
    parse with the classic layout).
    """
    out = _rpc("getAccountInfo", [token_address, {"encoding": "jsonParsed", "commitment": "finalized"}])
    if not out:
        return None
    try:
        info = out["result"]["value"]["data"]["parsed"]["info"]
        return {
            "mint_authority_live": info.get("mintAuthority") is not None,
            "freeze_authority_live": info.get("freezeAuthority") is not None,
            "supply": info.get("supply"),
            "decimals": info.get("decimals"),
        }
    except (KeyError, TypeError):
        return None
