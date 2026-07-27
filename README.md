# Qigong Telegram Bot

Telegram-бот школы цигун — **тонкий клиент** бэкенда `qigong_back` (источник истины).
Бот не хранит доменных данных: личность, подписки и контент живут в `qigong_back`.
Подписки выдаёт администратор командой `/grant`; платёжный провайдер не подключён —
`POST /api/v1/payments/create` намеренно отвечает 503.

## Стек

- Python 3.14
- aiogram 3.x (long polling; опционально self-hosted Bot API server для больших видео)
- httpx (клиент к `qigong_back`)
- pydantic-settings, structlog
- PDM

## Запуск

```powershell
pdm install
Copy-Item .env.example .env   # заполнить BOT_TOKEN, BACKEND_BASE_URL, BACKEND_BOT_KEY
pdm run bot
```

`BACKEND_BOT_KEY` должен совпадать с `BOT_API_KEY` в `qigong_back` (заголовок `X-Bot-Key`).

## Проверки

```powershell
pdm run lint
pdm run typecheck
pdm run check
```

## Структура

```text
src/qigong_tgbot/
  config.py        # настройки из окружения
  logging.py       # structlog
  texts.py         # тексты экранов (ТЗ-тексты — дословно)
  backend/         # HTTP-клиент qigong_back
  bot/
    factory.py     # сборка Bot + Dispatcher, polling
    middlewares/   # авторизация (telegram->JWT), обработка ошибок
    handlers/      # /start, меню
    keyboards/     # инлайн-клавиатуры
```
