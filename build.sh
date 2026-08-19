#!/bin/bash
# Empaqueta workflow/ en un .alfredworkflow instalable.
# El zip debe contener los ARCHIVOS en la raiz, no la carpeta workflow/.
set -euo pipefail
cd "$(dirname "$0")"
OUT="Safe-Cache-Cleaner.alfredworkflow"
rm -f "$OUT"
cd workflow
zip -q -X "../$OUT" targets.py scan.py clean.py info.plist icon.png icon.svg
cd ..
echo "-> $OUT ($(du -h "$OUT" | cut -f1))"
unzip -l "$OUT" | tail -3
