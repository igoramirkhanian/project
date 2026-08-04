#!/bin/bash

echo "Cleaning project..."

find . -type d -name "__pycache__" -exec rm -rf {} +

rm -rf .pytest_cache

echo "Done."
