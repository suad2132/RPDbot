# Образ чат-бота. База знаний (внутренние документы) в образ НЕ копируется: она подключается томом при запуске.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1

WORKDIR /app

# сначала зависимости: слой кэшируется, пока requirements.txt не менялся
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY SYSTEM_PROMPT.md ./
COPY config ./config
COPY src ./src
COPY scripts ./scripts

# обычный пользователь вместо root; каталоги для индекса и базы знаний заранее принадлежат ему
RUN useradd --create-home app && mkdir -p /app/vector_db /app/knowledge_base && chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3)"

CMD ["python", "scripts/docker_start.py"]
