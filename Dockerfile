# Single-container build: the React app is compiled, then served by the
# FastAPI backend from the same origin (no CORS, one URL). Used for the
# Hugging Face Spaces deployment (port 7860, non-root uid 1000), and runs the
# same way anywhere else: docker build -t rei . && docker run -p 7860:7860 rei

# ---- 1. Build the frontend ------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Empty base URL = same-origin API calls (the API serves this build).
ENV VITE_API_BASE_URL=""
RUN npm run build

# ---- 2. Backend runtime ---------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN useradd --create-home --uid 1000 user
WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY --chown=user backend/ ./
COPY --from=frontend --chown=user /app/frontend/dist /app/frontend/dist

USER user
ENV APP_ENV=production \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    PORT=7860
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
