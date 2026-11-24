#!/bin/bash

set -e

cd "$(dirname "$0")"

echo "Cleaning project..."

find . -type d \( \
    -name "__pycache__" \
    -o -name ".pytest_cache" \
    -o -name ".ruff_cache" \
    -o -name ".mypy_cache" \
    -o -name ".hypothesis" \
    -o -name ".import_linter_cache" \
\) -prune -exec rm -rf {} +

find . -type f \( \
    -name "*.pyc" \
    -o -name "*.pyo" \
\) -delete

echo "Cleaning completed."