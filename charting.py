from __future__ import annotations

from pathlib import Path
from tempfile import mkdtemp

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from indicators import ema
from signals import Signal


TMP_DIR = Path(mkdtemp(prefix="crypto_signal_charts_"))


def _price_fmt(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}"
    if value >= 1:
        return f"{value:,.3f}"
    return f"{value:.6f}"


def render_signal_chart(df_1h: pd.DataFrame, signal: Signal) -> Path:
    data = df_1h.tail(72).copy()
    data["ema20"] = ema(data["close"], 20)
    data["ema50"] = ema(data["close"], 50)
    x = mdates.date2num(data["open_time"].dt.to_pydatetime())

    fig = plt.figure(figsize=(12, 8))
    ax1 = fig.add_axes([0.08, 0.30, 0.88, 0.62])
    ax2 = fig.add_axes([0.08, 0.10, 0.88, 0.14], sharex=ax1)

    candle_width = 0.020
    for xi, row in zip(x, data.itertuples(index=False)):
        up = row.close >= row.open
        color = "#22c55e" if up else "#ef4444"
        ax1.vlines(xi, row.low, row.high, linewidth=1.0, color=color, alpha=0.95)
        body_low = min(row.open, row.close)
        body_h = max(abs(row.close - row.open), 1e-12)
        ax1.add_patch(plt.Rectangle((xi - candle_width / 2, body_low), candle_width, body_h, color=color, alpha=0.9))

    ax1.plot(x, data["ema20"], linewidth=1.3, label="EMA20")
    ax1.plot(x, data["ema50"], linewidth=1.3, label="EMA50")
    ax1.axhspan(signal.entry_low, signal.entry_high, alpha=0.15)
    ax1.axhline(signal.tp1, linestyle="--", linewidth=1)
    ax1.axhline(signal.tp2, linestyle="--", linewidth=1)
    ax1.axhline(signal.stop_loss, linestyle=":", linewidth=1.2)

    ax1.annotate(
        f"{signal.side} entry zone\n{_price_fmt(signal.entry_low)} - {_price_fmt(signal.entry_high)}",
        xy=(x[-1], signal.price),
        xytext=(x[-18], signal.price),
        arrowprops={"arrowstyle": "->"},
        fontsize=10,
        bbox={"boxstyle": "round,pad=0.4", "alpha": 0.15},
    )
    ax1.text(x[-1], signal.tp1, f" TP1 {_price_fmt(signal.tp1)}", va="bottom", fontsize=9)
    ax1.text(x[-1], signal.tp2, f" TP2 {_price_fmt(signal.tp2)}", va="bottom", fontsize=9)
    ax1.text(x[-1], signal.stop_loss, f" SL {_price_fmt(signal.stop_loss)}", va="top", fontsize=9)
    ax1.set_title(f"{signal.symbol} • 1H premium setup • {signal.side} • score {signal.score}/10")
    ax1.grid(alpha=0.15)
    ax1.legend(loc="upper left")
    ax1.yaxis.set_major_formatter(lambda v, p: _price_fmt(v))

    colors = ["#22c55e" if c >= o else "#ef4444" for o, c in zip(data["open"], data["close"])]
    ax2.bar(x, data["volume"], width=candle_width, color=colors, alpha=0.9)
    ax2.set_ylabel("Vol")
    ax2.grid(alpha=0.15)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%d %b\n%H:%M"))

    fig.autofmt_xdate()
    path = TMP_DIR / f"{signal.symbol}_{signal.side.lower()}_{int(data['open_time'].iloc[-1].timestamp())}.png"
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return path
