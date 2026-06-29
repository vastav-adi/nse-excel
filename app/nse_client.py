"""Client for fetching option chain data from NSE.

NSE protects its JSON endpoints behind a cookie that is only handed out when you
first visit a regular page with a browser-like User-Agent. This client mimics
that flow: hit the homepage to seed cookies, then call the JSON API reusing the
same session.

NSE retired the old `/api/option-chain-indices` endpoint. The current flow is:
  1. GET /api/option-chain-contract-info?symbol=SYM  -> list of expiry dates
  2. GET /api/option-chain-v3?type=Indices&symbol=SYM&expiry=DD-Mon-YYYY  (per expiry)

`fetch_raw` fetches the nearest N expiries and merges them into the same
`{"records": {"data": [...]}}` shape the rest of the app expects.
"""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Known index symbols use type=Indices; everything else is treated as equity.
INDEX_SYMBOLS = {
    "NIFTY",
    "BANKNIFTY",
    "FINNIFTY",
    "MIDCPNIFTY",
    "NIFTYNXT50",
}

_BASE = "https://www.nseindia.com"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"{_BASE}/option-chain",
    "Connection": "keep-alive",
}


class NSEError(RuntimeError):
    """Raised when NSE data cannot be retrieved or parsed."""


class NSEClient:
    """Synchronous NSE option-chain client backed by a cookie-bearing session."""

    def __init__(self, timeout: int | None = None) -> None:
        self._timeout = timeout or settings.nse_request_timeout
        self._client = httpx.Client(
            headers=_HEADERS,
            timeout=self._timeout,
            follow_redirects=True,
        )
        self._primed = False

    def __enter__(self) -> "NSEClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _prime(self) -> None:
        """Visit pages that set the cookies the JSON API requires."""
        try:
            self._client.get(_BASE, timeout=self._timeout)
            self._client.get(f"{_BASE}/option-chain", timeout=self._timeout)
            self._primed = True
        except httpx.HTTPError as exc:  # pragma: no cover - network failure
            raise NSEError(f"failed to prime NSE session: {exc}") from exc

    @staticmethod
    def _type_param(symbol: str) -> str:
        return "Indices" if symbol.upper() in INDEX_SYMBOLS else "Equity"

    def _get_json(self, path: str, params: dict | None = None) -> dict:
        """GET a JSON endpoint, re-priming once on an auth/HTML response."""
        if not self._primed:
            self._prime()
        url = f"{_BASE}{path}"
        try:
            resp = self._client.get(url, params=params)
            if resp.status_code in (401, 403):
                self._primed = False
                self._prime()
                resp = self._client.get(url, params=params)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise NSEError(f"NSE request to {path} failed: {exc}") from exc
        try:
            return resp.json()
        except ValueError as exc:
            raise NSEError(
                f"NSE returned non-JSON for {path} (likely a blocked request)"
            ) from exc

    def _get_expiries(self, symbol: str) -> list[str]:
        data = self._get_json(
            "/api/option-chain-contract-info", {"symbol": symbol.upper()}
        )
        expiries = data.get("expiryDates") or []
        if not expiries:
            raise NSEError(f"no expiry dates returned for {symbol}")
        return expiries

    def fetch_raw(self, symbol: str) -> dict:
        """Return a merged option-chain payload for the nearest expiries.

        Shaped as ``{"records": {"data": [...], "timestamp": ...,
        "underlyingValue": ...}}`` so the parser stays endpoint-agnostic.
        """
        symbol = symbol.upper()
        expiries = self._get_expiries(symbol)
        chosen = expiries[: max(1, settings.nse_max_expiries)]

        merged: list[dict] = []
        timestamp = None
        underlying = None
        for expiry in chosen:
            data = self._get_json(
                "/api/option-chain-v3",
                {
                    "type": self._type_param(symbol),
                    "symbol": symbol,
                    "expiry": expiry,
                },
            )
            records = data.get("records") or {}
            merged.extend(records.get("data") or [])
            timestamp = timestamp or records.get("timestamp")
            underlying = underlying or records.get("underlyingValue")

        if not merged:
            raise NSEError(
                f"NSE returned no option rows for {symbol} (expiries={chosen})"
            )

        return {
            "records": {
                "data": merged,
                "timestamp": timestamp,
                "underlyingValue": underlying,
                "expiryDates": chosen,
            }
        }
