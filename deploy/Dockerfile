# Один образ для identity и bank (разные команды запуска в compose).
FROM python:3.13-slim AS backend
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt ./requirements.txt
COPY libs ./libs
COPY services ./services
COPY scripts ./scripts
COPY .env.example ./.env.example
RUN grep -v '^-e' requirements.txt > /tmp/req.txt \
 && pip install -r /tmp/req.txt ./libs/py-common "gunicorn>=22" \
&& cp .env.example .env \
 && useradd -r app && chown -R app /app
USER app

# Фронтенд собираем отдельно, статику отдаёт Caddy.
FROM node:22-slim AS front
WORKDIR /f
COPY frontend-ng/package*.json ./
RUN npm ci
COPY frontend-ng ./
RUN npx ng build --configuration development
