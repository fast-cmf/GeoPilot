FROM python:3.14 AS base

ENV PYTHONUNBUFFERED=1
WORKDIR /app/backend

# Apply distribution security updates before building the runtime image.
RUN apt-get update \
    && apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

FROM base AS dependencies

ENV UV_COMPILE_BYTECODE=1
ENV UV_LINK_MODE=copy
ENV UV_INDEX_URL=https://pypi.org/simple

RUN python -m pip install --no-cache-dir --index-url https://pypi.org/simple uv==0.13.4

COPY ./backend/pyproject.toml ./backend/uv.lock ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

FROM base AS runtime

# The application and prestart/worker commands use the locked virtualenv.
# Do not ship pip's vendored dependencies or the uv build tool.
RUN python -m pip uninstall -y setuptools pip

ENV PATH="/app/backend/.venv/bin:$PATH"

ARG BUILD_MANIFEST=artifacts/geo/build-manifest.json

COPY --from=dependencies /app/backend/.venv /app/backend/.venv
COPY ./backend/pyproject.toml ./backend/uv.lock ./backend/alembic.ini ./
COPY ./backend/scripts ./scripts
COPY ./backend/app ./app
COPY ./editions /app/editions
COPY ${BUILD_MANIFEST} /app/build/build-manifest.json

ENV BUILD_MANIFEST_PATH=/app/build/build-manifest.json

CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
