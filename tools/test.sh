#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for file in laserbridge tools/*.sh tests/*.sh tests/net03/*.sh PKGBUILD; do bash -n "$file"; done
python3 -IB - <<'PY'
import ast
from pathlib import Path

for source in Path("tests/net03").glob("*.py"):
    ast.parse(source.read_text(), filename=str(source))
PY
python3 -B -m unittest discover -s tests -v
if command -v gs >/dev/null; then
  gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=nullpage tests/a4-test.ps
else
  echo 'SKIP: Ghostscript not installed'
fi
bash tools/install.sh --help
bash tools/uninstall.sh --help
bash tools/diagnose.sh --help
