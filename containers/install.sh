#!/bin/sh
set -eu
uv sync --locked --no-default-groups --no-install-project --no-editable "$@"
uv pip install --python /opt/venv/bin/python --no-deps /wheels/*.whl
