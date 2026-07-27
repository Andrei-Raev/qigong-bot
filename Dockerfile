# syntax=docker/dockerfile:1

FROM python:3.14-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PDM_CHECK_UPDATE=false \
    PYTHONPATH=/app/src \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

RUN pip install --no-cache-dir pdm

COPY pyproject.toml pdm.lock README.md ./
RUN pdm sync --prod --no-editable

COPY src ./src

CMD ["python", "-m", "qigong_tgbot"]
