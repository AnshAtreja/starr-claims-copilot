# One image for every Python process: the API, the claim worker, the core sync, the reconciliation
# and the mock core. Which one runs is the command in compose.yaml.
# Build from the repo root: docker build --file infra/app.Dockerfile .

FROM python:3.12.16-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /usr/local/bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1
WORKDIR /app
# The libraries first: they change seldom, so a change of our own code rebuilds only the last layer.
COPY pyproject.toml uv.lock ./
COPY packages/claims-core/pyproject.toml packages/claims-core/
COPY packages/claims-infra/pyproject.toml packages/claims-infra/
COPY services/api/pyproject.toml services/api/
COPY services/worker/pyproject.toml services/worker/
COPY services/core-mock/pyproject.toml services/core-mock/
COPY evals/pyproject.toml evals/
RUN uv sync --locked --no-dev --no-install-workspace \
      --package claims-api --package claims-worker --package core-mock
COPY packages packages
COPY services services
RUN uv sync --locked --no-dev --no-editable \
      --package claims-api --package claims-worker --package core-mock

FROM python:3.12.16-slim-trixie
RUN apt-get update \
  && apt-get install --yes --no-install-recommends tesseract-ocr \
  && rm -rf /var/lib/apt/lists/* \
  && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin starr
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY rulesets rulesets
# Pages are read side by side, each by a Tesseract of its own, so one thread each is quickest.
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_THREAD_LIMIT=1
USER starr
CMD ["uvicorn", "claims_api.main:app", "--host", "0.0.0.0", "--port", "8080"]
