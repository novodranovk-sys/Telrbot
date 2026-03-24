from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # Scheduling / anti-spam
    scan_interval_minutes: int = int(os.getenv("SCAN_INTERVAL_MINUTES", "30"))
    cooldown_hours: int = int(os.getenv("COOLDOWN_HOURS", "8"))
    top_n: int = int(os.getenv("TOP_N", "80"))
    max_signals_per_scan: int = int(os.getenv("MAX_SIGNALS_PER_SCAN", "4"))
    max_signals_per_day: int = int(os.getenv("MAX_SIGNALS_PER_DAY", "18"))
    min_signal_score: float = float(os.getenv("MIN_SIGNAL_SCORE", "7.2"))
    scan_concurrency: int = int(os.getenv("SCAN_CONCURRENCY", "6"))

    # Universe selection on Bybit spot
    min_turnover_usdt_24h: float = float(os.getenv("MIN_TURNOVER_USDT_24H", "2000000"))
    min_last_price: float = float(os.getenv("MIN_LAST_PRICE", "0.000001"))
    universe_quote_coin: str = os.getenv("UNIVERSE_QUOTE_COIN", "USDT")

    # Branding
    app_name: str = os.getenv("APP_NAME", "Crypto Trap Signals • Bybit Edition")
    public_channel_url: str = os.getenv("PUBLIC_CHANNEL_URL", "")
    support_username: str = os.getenv("SUPPORT_USERNAME", "")
    disclaimer: str = os.getenv(
        "DISCLAIMER",
        "Не финансовый совет. Используй риск-менеджмент и не входи на весь депозит.",
    )

    # UX
    send_charts: bool = _bool("SEND_CHARTS", "true")
    send_startup_message: bool = _bool("SEND_STARTUP_MESSAGE", "true")
    free_preview_mode: bool = _bool("FREE_PREVIEW_MODE", "false")


settings = Settings()
