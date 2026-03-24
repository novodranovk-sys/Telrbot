from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from config import settings
from market_data import build_universe, fetch_pair_data
from signals import Signal, build_signal

logger = logging.getLogger(__name__)


class SignalScanner:
    def __init__(self) -> None:
        self.universe: List[str] = []
        self.last_scan_at: datetime | None = None
        self.alert_cache: Dict[str, datetime] = {}
        self.daily_counter: Dict[str, int] = defaultdict(int)
        self.daily_date = datetime.now(timezone.utc).date()
        self.last_results: List[Signal] = []

    async def warmup(self) -> None:
        self.universe = await build_universe(settings.top_n)

    def _reset_daily_counter_if_needed(self) -> None:
        now_date = datetime.now(timezone.utc).date()
        if now_date != self.daily_date:
            self.daily_counter.clear()
            self.daily_date = now_date

    def _cache_key(self, signal: Signal) -> str:
        return f"{signal.symbol}:{signal.side}"

    def _is_cooled_down(self, signal: Signal) -> bool:
        key = self._cache_key(signal)
        ts = self.alert_cache.get(key)
        if ts is None:
            return False
        return datetime.now(timezone.utc) - ts < timedelta(hours=settings.cooldown_hours)

    def _can_send_today(self, signal: Signal) -> bool:
        self._reset_daily_counter_if_needed()
        return self.daily_counter[self._cache_key(signal)] < 1 and sum(self.daily_counter.values()) < settings.max_signals_per_day

    def _remember(self, signal: Signal) -> None:
        key = self._cache_key(signal)
        self.alert_cache[key] = datetime.now(timezone.utc)
        self.daily_counter[key] += 1

    async def scan_symbol(self, symbol: str) -> Signal | None:
        try:
            df_1h, df_h4 = await fetch_pair_data(symbol)
            signal = build_signal(symbol, df_1h, df_h4)
            if signal is None or signal.score < settings.min_signal_score:
                return None
            if self._is_cooled_down(signal) or not self._can_send_today(signal):
                return None
            self._remember(signal)
            return signal
        except Exception as exc:
            logger.warning("Scan failed for %s: %s", symbol, exc)
            return None

    async def run_scan(self) -> List[Signal]:
        if not self.universe:
            await self.warmup()

        semaphore = asyncio.Semaphore(settings.scan_concurrency)

        async def wrapped(symbol: str):
            async with semaphore:
                return await self.scan_symbol(symbol)

        results = await asyncio.gather(*[wrapped(s) for s in self.universe])
        signals = [x for x in results if x is not None]
        signals.sort(key=lambda x: (x.score, x.expected_move_pct, x.risk_reward), reverse=True)
        signals = signals[: settings.max_signals_per_scan]
        self.last_scan_at = datetime.now(timezone.utc)
        self.last_results = signals
        return signals

    def status(self) -> dict:
        sent_today = sum(self.daily_counter.values())
        return {
            "universe_size": len(self.universe),
            "last_scan_at": self.last_scan_at.isoformat() if self.last_scan_at else None,
            "last_results_count": len(self.last_results),
            "cooldown_hours": settings.cooldown_hours,
            "min_signal_score": settings.min_signal_score,
            "max_signals_per_scan": settings.max_signals_per_scan,
            "sent_today": sent_today,
            "scan_interval_minutes": settings.scan_interval_minutes,
            "venue": "Bybit spot",
        }

    def preview_universe(self, n: int = 20) -> List[str]:
        return self.universe[:n]

    def dump_last_results(self) -> List[dict]:
        return [asdict(x) for x in self.last_results]
