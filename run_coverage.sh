#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [[ ! -d ".venv" ]]; then
  echo "Error: .venv was not found in $ROOT_DIR"
  echo "Create it first with: python3 -m venv .venv"
  exit 1
fi

if ! .venv/bin/python -m pytest --help >/dev/null 2>&1; then
  echo "Error: pytest is not available in .venv"
  echo "Install dependencies with: .venv/bin/pip install -r requirements-dev.txt"
  exit 1
fi

if ! .venv/bin/python -m pytest --help | grep -q -- "--cov"; then
  echo "Error: pytest-cov is not installed in .venv"
  echo "Install it with: .venv/bin/pip install pytest-cov"
  echo "Or: .venv/bin/pip install -r tests/aws_ground_truth/requirements-test.txt"
  exit 1
fi

echo "Running unit + AWS Ground Truth coverage..."

.venv/bin/python -m pytest tests/unit tests/aws_ground_truth \
  --cov=lambda_code \
  --cov=fannie_aws_project \
  --cov-report=term-missing \
  --cov-report=html

echo
echo "Coverage HTML report:"
echo "  $ROOT_DIR/htmlcov/index.html"
