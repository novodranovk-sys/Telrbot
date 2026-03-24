from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd

from indicators import atr, ema, pct_distance, rsi, sma, zscore_from_ema


@dataclass
class Signal:
    symbol: str
    side: str
    score: float
    strength_label: str
    price: float
    entry_low: float
    entry_high: float
    tp1: float
    tp2: float
    stop_loss: float
    expected_move_pct: float
    risk_reward: float
    zscore: float
    rsi: float
    vol_ratio: float
    h4_trend: str
    h4_bias_score: float
    trap_label: str
    setup_summary: str
    risk_label: str
    timeframe: str = "1H"


def _prepare_1h(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["ema20"] = ema(out["close"], 20)
    out["ema50"] = ema(out["close"], 50)
    out["rsi14"] = rsi(out["close"], 14)
    out["zscore"] = zscore_from_ema(out["close"], 20)
    out["vol_sma20"] = sma(out["volume"], 20)
    out["vol_ratio"] = out["volume"] / out["vol_sma20"]
    out["atr14"] = atr(out, 14)
    return out


def _prepare_h4(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["ema50"] = ema(out["close"], 50)
    out["ema200"] = ema(out["close"], 200)
    out["rsi14"] = rsi(out["close"], 14)
    return out


def _trap_long(df: pd.DataFrame, lookback: int = 20) -> bool:
    row = df.iloc[-1]
    prev = df.iloc[-(lookback + 1):-1]
    sweep_level = prev["low"].min()
    body = abs(row["close"] - row["open"])
    lower_wick = min(row["open"], row["close"]) - row["low"]
    return bool(row["low"] < sweep_level and row["close"] > sweep_level and lower_wick > body)


def _trap_short(df: pd.DataFrame, lookback: int = 20) -> bool:
    row = df.iloc[-1]
    prev = df.iloc[-(lookback + 1):-1]
    sweep_level = prev["high"].max()
    body = abs(row["close"] - row["open"])
    upper_wick = row["high"] - max(row["open"], row["close"])
    return bool(row["high"] > sweep_level and row["close"] < sweep_level and upper_wick > body)


def _strength_label(score: float) -> str:
    if score >= 9.0:
        return "ELITE"
    if score >= 8.2:
        return "STRONG"
    if score >= 7.2:
        return "VALID"
    return "WEAK"


def _risk_label(rr: float, atr_pct: float) -> str:
    if rr >= 2.0 and atr_pct <= 3.0:
        return "Low"
    if rr >= 1.4 and atr_pct <= 4.5:
        return "Medium"
    return "High"


def build_signal(symbol: str, df_1h: pd.DataFrame, df_h4: pd.DataFrame) -> Optional[Signal]:
    if len(df_1h) < 80 or len(df_h4) < 210:
        return None

    h1 = _prepare_1h(df_1h)
    h4 = _prepare_h4(df_h4)
    r1 = h1.iloc[-1]
    r4 = h4.iloc[-1]

    trend_up = bool(r4["close"] > r4["ema200"] and r4["ema50"] > r4["ema200"] and r4["rsi14"] >= 48)
    trend_down = bool(r4["close"] < r4["ema200"] and r4["ema50"] < r4["ema200"] and r4["rsi14"] <= 52)

    vol_ratio = float(r1["vol_ratio"])
    z = float(r1["zscore"])
    rsi_now = float(r1["rsi14"])
    atr_now = float(r1["atr14"])
    price = float(r1["close"])

    vol_ok = vol_ratio >= 1.8
    mr_long = z <= -2.15 and rsi_now <= 36
    mr_short = z >= 2.15 and rsi_now >= 64
    trap_long = _trap_long(h1)
    trap_short = _trap_short(h1)

    h4_bias_score = round(
        abs(pct_distance(float(r4["ema50"]), float(r4["ema200"]))) * 0.18 + abs(float(r4["rsi14"]) - 50) * 0.04,
        2,
    )
    atr_pct = abs(atr_now / price * 100) if price else 0.0

    if trend_up and vol_ok and mr_long and trap_long:
        entry_low = price - atr_now * 0.15
        entry_high = price + atr_now * 0.15
        stop_loss = price - atr_now * 1.2
        tp1 = float(r1["ema20"])
        tp2 = max(float(r1["ema50"]), price + atr_now * 2.0)
        expected_move_pct = max((tp2 - price) / price * 100, 0)
        rr = max((tp2 - price) / max(price - stop_loss, 1e-9), 0)
        score = (
            abs(z) * 1.7
            + max(vol_ratio - 1.0, 0) * 1.2
            + h4_bias_score * 0.85
            + (36 - rsi_now) * 0.05
            + 1.2
        )
        score = round(min(score, 10.0), 2)
        return Signal(
            symbol=symbol,
            side="LONG",
            score=score,
            strength_label=_strength_label(score),
            price=round(price, 8),
            entry_low=round(entry_low, 8),
            entry_high=round(entry_high, 8),
            tp1=round(tp1, 8),
            tp2=round(tp2, 8),
            stop_loss=round(stop_loss, 8),
            expected_move_pct=round(expected_move_pct, 2),
            risk_reward=round(rr, 2),
            zscore=round(z, 2),
            rsi=round(rsi_now, 2),
            vol_ratio=round(vol_ratio, 2),
            h4_trend="BULLISH",
            h4_bias_score=h4_bias_score,
            trap_label="Bear trap → reversal up",
            setup_summary="1H mean reversion + volume spike + liquidity sweep low + H4 bullish filter",
            risk_label=_risk_label(rr, atr_pct),
        )

    if trend_down and vol_ok and mr_short and trap_short:
        entry_low = price - atr_now * 0.15
        entry_high = price + atr_now * 0.15
        stop_loss = price + atr_now * 1.2
        tp1 = float(r1["ema20"])
        tp2 = min(float(r1["ema50"]), price - atr_now * 2.0)
        expected_move_pct = max((price - tp2) / price * 100, 0)
        rr = max((price - tp2) / max(stop_loss - price, 1e-9), 0)
        score = (
            abs(z) * 1.7
            + max(vol_ratio - 1.0, 0) * 1.2
            + h4_bias_score * 0.85
            + (rsi_now - 64) * 0.05
            + 1.2
        )
        score = round(min(score, 10.0), 2)
        return Signal(
            symbol=symbol,
            side="SHORT",
            score=score,
            strength_label=_strength_label(score),
            price=round(price, 8),
            entry_low=round(entry_low, 8),
            entry_high=round(entry_high, 8),
            tp1=round(tp1, 8),
            tp2=round(tp2, 8),
            stop_loss=round(stop_loss, 8),
            expected_move_pct=round(expected_move_pct, 2),
            risk_reward=round(rr, 2),
            zscore=round(z, 2),
            rsi=round(rsi_now, 2),
            vol_ratio=round(vol_ratio, 2),
            h4_trend="BEARISH",
            h4_bias_score=h4_bias_score,
            trap_label="Bull trap → reversal down",
            setup_summary="1H mean reversion + volume spike + liquidity sweep high + H4 bearish filter",
            risk_label=_risk_label(rr, atr_pct),
        )

    return None
