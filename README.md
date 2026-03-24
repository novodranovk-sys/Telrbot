# Crypto Trap Signals — Bybit Edition

Готовая версия бота под Railway без CoinGecko и без Binance.

Что изменено:
- источник рыночных данных: **Bybit V5 API**
- universe: **самые ликвидные Bybit Spot USDT-пары**, а не market-cap top-200
- свечи: **Bybit Kline 1H и 4H**
- логика сигнала сохранена: `1H mean reversion + volume spike + trap + H4 filter`
- красивые Telegram-сообщения и PNG-графики
- более безопасные значения по умолчанию для Railway, чтобы не ловить rate limit

Почему universe теперь не "top-200 по market cap":
Bybit V5 отдаёт список инструментов и тикеры, но не ранжирование монет по рыночной капитализации. Поэтому эта версия честно использует **топ ликвидных Bybit Spot USDT-пар по 24h turnover**. Официальные Bybit-эндпоинты для этого: `Get Instruments Info`, `Get Tickers`, `Get Kline`. citeturn565387search0turn565387search1turn565387search3

## Что умеет бот
- команды `/start /help /status /scan /top /last /demo`
- графики с entry / TP / SL
- score 0–10 и метки `VALID / STRONG / ELITE`
- cooldown от повторных сигналов
- ручной и автоматический scan
- только сигналы, без автоторговли

## Railway
1. Создай новый GitHub-репозиторий.
2. Загрузи в него **все файлы из этой папки**.
3. На Railway сделай `Deploy from GitHub repo`.
4. В `Variables` добавь:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
5. Нажми `Redeploy`.
6. В Telegram отправь боту `/demo`.

## Рекомендуемые значения
- `SCAN_INTERVAL_MINUTES=30`
- `TOP_N=80`
- `MAX_SIGNALS_PER_SCAN=4`

## Официальные Bybit-эндпоинты
- `GET /v5/market/instruments-info` для spot-инструментов; у spot нет пагинации. citeturn565387search0
- `GET /v5/market/tickers` для `lastPrice`, `volume24h`, `turnover24h`. citeturn565387search1
- `GET /v5/market/kline` для исторических свечей. citeturn565387search3
