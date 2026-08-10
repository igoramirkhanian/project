#!/bin/bash

OUTPUT="example.txt"

echo "PROJECT EXPORT" > "$OUTPUT"
echo "================" >> "$OUTPUT"
echo "Дата и время экспорта: $(date)" >> "$OUTPUT"
echo "" >> "$OUTPUT"

find . -type f -name "*.py" \
    -not -path "./.git/*" \
    -not -path "./.pytest_cache/*" \
    -not -path "./.ruff_cache/*" \
    -not -path "./.mypy_cache/*" \
    -not -path "./__pycache__/*" \
    -not -path "*/__pycache__/*" \
    -print0 |
while IFS= read -r -d '' file
do
    echo "===== FILE: $file =====" >> "$OUTPUT"
    cat "$file" >> "$OUTPUT"
    echo "" >> "$OUTPUT"
    echo "" >> "$OUTPUT"
done

echo "Экспорт завершён: $OUTPUT"