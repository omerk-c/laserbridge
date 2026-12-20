#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
for file in laserbridge tools/*.sh PKGBUILD; do bash -n "$file"; done
python3 -m unittest discover -s tests -v
if command -v gs >/dev/null; then
  gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=nullpage tests/a4-test.ps
else
  echo 'SKIP: Ghostscript not installed'
fi
bash tools/install.sh --help
bash tools/uninstall.sh --help
bash tools/diagnose.sh
