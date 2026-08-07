#!/bin/bash

OUTPUT="project_export.txt"

echo "PROJECT EXPORT" > "$OUTPUT"
echo "================" >> "$OUTPUT"
echo "Дата и время экспорта: $(date)" >> "$OUTPUT"
echo "" >> "$OUTPUT"

find . -name "*.py" \
-not -path "./.git/*" \
-not -path "./.pytest_cache/*" \
-not -path "./.ruff_cache/*" \
| while read file
do
    echo "===== FILE: $file =====" >> "$OUTPUT"
    cat "$file" >> "$OUTPUT"
    echo "" >> "$OUTPUT"
    echo "" >> "$OUTPUT"
done

echo "Экспорт завершён: $OUTPUT"