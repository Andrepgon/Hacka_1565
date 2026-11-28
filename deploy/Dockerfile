# One image: front (Vite build) + backend (FastAPI) on the same origin.
# Build context = the folder with backend/ and front/ (the product root;
# templates/ inside the knowledge base):
#   docker build -f deploy/Dockerfile -t app .
# Layout inside the image mirrors the repo, so the backend finds ../front/dist:
#   /app/backend   (WORKDIR, uvicorn runs here)
#   /app/front/dist

# ---------- stage 1: front ----------
FROM node:22-slim AS front
ENV CI=1
RUN npm install -g pnpm@10
WORKDIR /src/front
# deps first (cached while package.json/lock do not change)
COPY front/package.json front/pnpm-lock.yaml* ./
RUN if [ -f pnpm-lock.yaml ]; then pnpm install --frozen-lockfile; else pnpm install; fi
COPY front/ ./
# public key, baked into the bundle at build time (optional)
ARG VITE_MAPTILER_API_KEY=""
ENV VITE_MAPTILER_API_KEY=$VITE_MAPTILER_API_KEY
RUN pnpm run build

# ---------- stage 2: backend ----------
FROM python:3.12-slim AS app
COPY --from=ghcr.io/astral-sh/uv:0.13.3 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PORT=8000
WORKDIR /app/backend
# deps layer: only pyproject + lock, so code changes do not reinstall everything
COPY backend/pyproject.toml backend/uv.lock* ./
RUN if [ -f uv.lock ]; then uv sync --frozen --no-dev --no-install-project; \
    else uv sync --no-dev --no-install-project; fi
COPY backend/ ./
RUN if [ -f uv.lock ]; then uv sync --frozen --no-dev; else uv sync --no-dev; fi
# front last: a new front build does not invalidate the backend layers
COPY --from=front /src/front/dist /app/front/dist

RUN useradd --create-home --uid 10001 appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s --retries=5 \
  CMD python -c "import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=3)"
# Railway injects PORT; --proxy-headers so URLs/scheme are right behind its proxy.
# app.main:app is the module-level app (app = create_app()), same as in local runs.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 75"]
