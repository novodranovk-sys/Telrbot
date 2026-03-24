from __future__ import annotations

import asyncio
from typing import Any, Dict, List

import aiohttp
import pandas as pd

from config import settings

BYBIT_BASE = "https://api.bybit.com"


class MarketDataError(Exception):
    pass


async def _get_json(
    session: aiohttp.ClientSession,
    url: str,
    params: dict | None = None,
    retries: int = 4,
) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                text = await resp.text()
                if resp.status in {429, 500, 502, 503, 504}:
                    wait_s = min(2 ** attempt, 8)
                    await asyncio.sleep(wait_s)
                    last_error = MarketDataError(f"HTTP {resp.status} for {url}: {text[:300]}")
                    continue
                if resp.status >= 400:
                    raise MarketDataError(f"HTTP {resp.status} for {url}: {text[:300]}")
                data = await resp.json()
                if str(data.get("retCode", 0)) not in {"0", "None"}:
                    raise MarketDataError(f"Bybit retCode={data.get('retCode')} retMsg={data.get('retMsg')}")
                return data
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            last_error = exc
            await asyncio.sleep(min(2 ** attempt, 8))
    raise MarketDataError(str(last_error) if last_error else f"Unknown error for {url}")


async def fetch_bybit_spot_instruments() -> List[dict]:
    async with aiohttp.ClientSession() as session:
        data = await _get_json(
            session,
            f"{BYBIT_BASE}/v5/market/instruments-info",
            params={"category": "spot"},
        )
    return data.get("result", {}).get("list", [])


async def fetch_bybit_spot_tickers() -> List[dict]:
    async with aiohttp.ClientSession() as session:
        data = await _get_json(
            session,
            f"{BYBIT_BASE}/v5/market/tickers",
            params={"category": "spot"},
        )
    return data.get("result", {}).get("list", [])


async def build_universe(top_n: int | None = None) -> List[str]:
    top_n = top_n or settings.top_n
    instruments, tickers = await asyncio.gather(fetch_bybit_spot_instruments(), fetch_bybit_spot_tickers())

    allowed_symbols: Dict[str, dict] = {}
    quote_coin = settings.universe_quote_coin.upper()

    for item in instruments:
        symbol = (item.get("symbol") or "").upper()
        status = (item.get("status") or "").lower()
        quote = (item.get("quoteCoin") or "").upper()
        if not symbol or quote != quote_coin:
            continue
        if status not in {"trading", "online"}:
            continue
        allowed_symbols[symbol] = item

    ranked: List[tuple[str, float]] = []
    for ticker in tickers:
        symbol = (ticker.get("symbol") or "").upper()
        if symbol not in allowed_symbols:
            continue
        try:
            turnover = float(ticker.get("turnover24h") or 0)
            last_price = float(ticker.get("lastPrice") or 0)
        except (TypeError, ValueError):
            continue
        if turnover < settings.min_turnover_usdt_24h or last_price < settings.min_last_price:
            continue
        ranked.append((symbol, turnover))

    ranked.sort(key=lambda x: x[1], reverse=True)
    return [symbol for symbol, _ in ranked[:top_n]]


_INTERVAL_MAP = {
    "1h": "60",
    "4h": "240",
    "60": "60",
    "240": "240",
}


async def fetch_klines(symbol: str, interval: str, limit: int = 300) -> pd.DataFrame:
    bybit_interval = _INTERVAL_MAP.get(interval, interval)
    async with aiohttp.ClientSession() as session:
        data = await _get_json(
            session,
            f"{BYBIT_BASE}/v5/market/kline",
            params={
                "category": "spot",
                "symbol": symbol,
                "interval": bybit_interval,
                "limit": min(int(limit), 1000),
            },
        )
    raw = data.get("result", {}).get("list", [])
    if not raw:
        raise MarketDataError(f"No kline data for {symbol} {interval}")

    rows = []
    for x in raw:
        rows.append(
            {
                "open_time": pd.to_datetime(int(x[0]), unit="ms", utc=True),
                "open": float(x[1]),
                "high": float(x[2]),
                "low": float(x[3]),
                "close": float(x[4]),
                "volume": float(x[5]),
                "turnover": float(x[6]) if len(x) > 6 else 0.0,
            }
        )
    df = pd.DataFrame(rows).sort_values("open_time").reset_index(drop=True)
    if len(df) >= 2:
        delta = df["open_time"].iloc[-1] - df["open_time"].iloc[-2]
    else:
        delta = pd.Timedelta(hours=1)
    df["close_time"] = df["open_time"] + delta
    return df


async def fetch_pair_data(symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_1h, df_h4 = await asyncio.gather(
        fetch_klines(symbol, "1h", 260),
        fetch_klines(symbol, "4h", 260),
    )
    return df_1h, df_h4
