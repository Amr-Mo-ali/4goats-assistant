# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2 AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.2@sha256:c4f5de312ee66d46810635ffc5df34a1973ba753e7241ce3a08ef979ddd7bea5 /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv SOURCE_DATE_EPOCH=315532800
WORKDIR /build
COPY pyproject.toml uv.lock README.md ./
COPY containers/build-constraints.txt containers/install.sh ./containers/
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /opt/build --python /usr/local/bin/python && \
    uv pip install --python /opt/build/bin/python --require-hashes -r containers/build-constraints.txt && \
    uv build --python /opt/build/bin/python --no-build-isolation --wheel --out-dir /wheels

FROM build AS build-core
RUN --mount=type=cache,target=/root/.cache/uv sh containers/install.sh

FROM build AS build-integrations
RUN --mount=type=cache,target=/root/.cache/uv sh containers/install.sh --group generation --group observability

FROM build AS build-test
RUN --mount=type=cache,target=/root/.cache/uv sh containers/install.sh --group dev

FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2 AS runtime
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LANG=C.UTF-8 HOME=/home/app \
    HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
WORKDIR /opt/fourgoats
COPY containers/entrypoint.py ./
COPY scripts/evaluate_curated_corpus.py ./tooling/
USER 10001:10001
ENTRYPOINT ["/opt/venv/bin/python", "/opt/fourgoats/entrypoint.py"]
CMD ["python", "-m", "uvicorn", "fourgoats_assistant.entrypoints.http:create_app", "--factory", "--host", "0.0.0.0", "--port", "8010"]

FROM runtime AS integrations
COPY --from=build-integrations /opt/venv /opt/venv

FROM runtime AS test
COPY --from=build-test /opt/venv /opt/venv
WORKDIR /opt/project
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY tests ./tests
COPY scripts ./scripts
COPY examples ./examples
COPY docs ./docs
COPY containers ./containers
COPY Dockerfile compose.yaml compose.test.yaml ./
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", "/tmp/pure-tests"]

FROM runtime AS core
COPY --from=build-core /opt/venv /opt/venv
