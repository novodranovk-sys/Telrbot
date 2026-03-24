from __future__ import annotations

import logging
from pathlib import Path

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from charting import render_signal_chart
from config import settings
from market_data import fetch_klines
from scanner import SignalScanner
from signals import Signal

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

scanner = SignalScanner()


def fmt_price(v: float) -> str:
    if v >= 1000:
        return f"{v:,.0f}"
    if v >= 1:
        return f"{v:,.4f}"
    return f"{v:.6f}"


def score_bar(score: float) -> str:
    filled = max(1, min(10, round(score)))
    return "🟩" * filled + "⬜" * (10 - filled)


def signal_caption(signal: Signal, public_preview: bool = False) -> str:
    side_emoji = "🟢" if signal.side == "LONG" else "🔴"
    strength_emoji = "👑" if signal.strength_label == "ELITE" else "🔥" if signal.strength_label == "STRONG" else "⚡"

    lines = [
        f"🚨 <b>{settings.app_name}</b>",
        f"{side_emoji} <b>{signal.symbol}</b> • <b>{signal.side}</b> • <b>{signal.timeframe}</b>",
        f"🏦 Биржа: <b>Bybit Spot</b>",
        f"{strength_emoji} Класс сигнала: <b>{signal.strength_label}</b>",
        f"📊 Score: <b>{signal.score}/10</b>",
        f"{score_bar(signal.score)}",
        "",
        f"💰 Текущая цена: <code>{fmt_price(signal.price)}</code>",
    ]

    if public_preview or settings.free_preview_mode:
        lines += [
            f"🎯 Потенциал движения: <b>{signal.expected_move_pct:.2f}%</b>",
            f"🧠 Сетап: {signal.setup_summary}",
            "",
            "🔒 Полные входы / TP / SL доступны в premium-версии сигнала.",
        ]
    else:
        lines += [
            f"📍 Зона входа: <code>{fmt_price(signal.entry_low)}</code> – <code>{fmt_price(signal.entry_high)}</code>",
            f"🎯 TP1: <code>{fmt_price(signal.tp1)}</code>",
            f"🎯 TP2: <code>{fmt_price(signal.tp2)}</code>",
            f"⛔ SL: <code>{fmt_price(signal.stop_loss)}</code>",
            "",
            f"📈 Потенциал: <b>{signal.expected_move_pct:.2f}%</b>",
            f"⚖️ Risk/Reward: <b>{signal.risk_reward:.2f}</b>",
            f"🧯 Риск: <b>{signal.risk_label}</b>",
            "",
            "<b>Подтверждения сетапа</b>",
            f"• Mean reversion: z-score <code>{signal.zscore}</code>",
            f"• RSI(14): <code>{signal.rsi}</code>",
            f"• Объём: <code>{signal.vol_ratio}x</code> к среднему",
            f"• Trap: <b>{signal.trap_label}</b>",
            f"• H4 filter: <b>{signal.h4_trend}</b> (bias <code>{signal.h4_bias_score}</code>)",
            "",
            f"🧠 Идея: {signal.setup_summary}",
        ]

    if settings.public_channel_url:
        lines.append(f"📣 Канал: {settings.public_channel_url}")
    if settings.support_username:
        lines.append(f"💬 Поддержка: {settings.support_username}")

    lines += ["", f"⚠️ {settings.disclaimer}"]
    return "\n".join(lines)


def format_status(data: dict) -> str:
    return (
        f"<b>{settings.app_name} • status</b>\n"
        f"Биржа: <code>{data['venue']}</code>\n"
        f"Universe size: <code>{data['universe_size']}</code>\n"
        f"Last scan: <code>{data['last_scan_at']}</code>\n"
        f"Signals last run: <code>{data['last_results_count']}</code>\n"
        f"Scan interval: <code>{data['scan_interval_minutes']}m</code>\n"
        f"Cooldown: <code>{data['cooldown_hours']}h</code>\n"
        f"Min score: <code>{data['min_signal_score']}</code>\n"
        f"Max per scan: <code>{data['max_signals_per_scan']}</code>\n"
        f"Sent today: <code>{data['sent_today']}</code>"
    )


async def send_signal_message(bot, chat_id: str, signal: Signal) -> None:
    if settings.send_charts:
        try:
            df = await fetch_klines(signal.symbol, "1h", 120)
            chart_path = render_signal_chart(df, signal)
            with Path(chart_path).open("rb") as img:
                await bot.send_photo(
                    chat_id=chat_id,
                    photo=img,
                    caption=signal_caption(signal),
                    parse_mode=ParseMode.HTML,
                )
            return
        except Exception as exc:
            logger.warning("Chart send failed for %s: %s", signal.symbol, exc)
    await bot.send_message(chat_id=chat_id, text=signal_caption(signal), parse_mode=ParseMode.HTML)


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        f"Привет. Это <b>{settings.app_name}</b>.\n\n"
        "Бот ищет premium-сетапы на <b>Bybit Spot</b> по самым ликвидным USDT-парам:\n"
        "• 1H mean reversion\n"
        "• volume spike\n"
        "• trap / liquidity sweep\n"
        "• H4 trend filter\n\n"
        "Команды: /help /status /scan /top /last /demo\n"
        "Автоторговли нет — только красивые сигналы и графики."
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "/status — состояние сканера\n"
        "/scan — ручной запуск сканирования\n"
        "/top — превью universe\n"
        "/last — последние найденные сигналы\n"
        "/demo — пример premium-сигнала\n\n"
        "Railway держит бота онлайн 24/7."
    )
    await update.message.reply_text(text, parse_mode=ParseMode.HTML)


async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(format_status(scanner.status()), parse_mode=ParseMode.HTML)


async def top_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not scanner.universe:
        await scanner.warmup()
    preview = scanner.preview_universe(40)
    await update.message.reply_text("🪙 Universe (Bybit spot):\n" + ", ".join(preview))


async def demo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    demo = Signal(
        symbol="BTCUSDT",
        side="LONG",
        score=8.9,
        strength_label="ELITE",
        price=63420,
        entry_low=63280,
        entry_high=63520,
        tp1=64150,
        tp2=64980,
        stop_loss=62780,
        expected_move_pct=2.46,
        risk_reward=2.05,
        zscore=-2.8,
        rsi=31.4,
        vol_ratio=2.35,
        h4_trend="BULLISH",
        h4_bias_score=2.4,
        trap_label="Bear trap → reversal up",
        setup_summary="1H mean reversion + volume spike + liquidity sweep low + H4 bullish filter",
        risk_label="Medium",
    )
    await update.message.reply_text(signal_caption(demo), parse_mode=ParseMode.HTML)


async def scan_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("🔎 Ищу лучшие сетапы на Bybit Spot...")
    signals = await scanner.run_scan()
    if not signals:
        await update.message.reply_text("Сейчас quiet market: новых сильных сигналов нет.")
        return
    for sig in signals:
        await send_signal_message(update.get_bot(), update.effective_chat.id, sig)


async def last_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not scanner.last_results:
        await update.message.reply_text("Пока нет последних сигналов. Сначала используй /scan")
        return
    for sig in scanner.last_results[:3]:
        await update.message.reply_text(signal_caption(sig), parse_mode=ParseMode.HTML)


async def scheduled_scan(context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = settings.telegram_chat_id
    if not chat_id:
        logger.warning("TELEGRAM_CHAT_ID is not set; skipping scheduled send")
        return
    signals = await scanner.run_scan()
    if not signals:
        logger.info("No signals on scheduled scan")
        return
    for sig in signals:
        await send_signal_message(context.bot, chat_id, sig)


async def post_init(app) -> None:
    await scanner.warmup()
    app.job_queue.run_repeating(
        scheduled_scan,
        interval=settings.scan_interval_minutes * 60,
        first=20,
        name="signal_scan",
    )
    logger.info("Universe loaded: %s symbols", len(scanner.universe))
    if settings.telegram_chat_id and settings.send_startup_message:
        await app.bot.send_message(
            chat_id=settings.telegram_chat_id,
            text=(
                f"✅ <b>{settings.app_name}</b> запущен.\n"
                f"Биржа: <code>Bybit Spot</code>\n"
                f"Universe: <code>{len(scanner.universe)}</code> пар\n"
                f"Scan interval: <code>{settings.scan_interval_minutes}m</code>\n"
                f"Min score: <code>{settings.min_signal_score}</code>"
            ),
            parse_mode=ParseMode.HTML,
        )


def main() -> None:
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")

    app = ApplicationBuilder().token(settings.telegram_bot_token).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("top", top_cmd))
    app.add_handler(CommandHandler("scan", scan_cmd))
    app.add_handler(CommandHandler("last", last_cmd))
    app.add_handler(CommandHandler("demo", demo_cmd))
    app.run_polling(close_loop=False)


if __name__ == "__main__":
    main()
