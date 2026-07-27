"""Bot-local operational strings.

NO-FALLBACKS rule: every user-facing *material* string (screen texts, button
labels, prices, help, documents, videos) comes from the backend at runtime
(``bot_screens`` content block and friends). The ONLY strings allowed here are
minimal operational errors shown when the backend itself is unreachable.
"""

# Shown when the backend is unreachable or returns an unexpected failure and we
# cannot render the proper backend-served copy.
SERVICE_UNAVAILABLE = "Сервис временно недоступен, попробуй позже."
