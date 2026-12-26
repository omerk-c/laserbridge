#!/usr/bin/env bash
# Execute only a reviewed recipe, in an unprivileged disposable environment.
set -euo pipefail
export LC_ALL=C
[[ $EUID -ne 0 ]] || { echo 'Refusing privileged package staging' >&2; exit 1; }
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
umask 077
stage=$(mktemp -d)
readonly stage
trap 'rm -rf -- "$stage"' EXIT
srcdir=$PWD
pkgdir=$stage/pkg
# shellcheck source=PKGBUILD
source ./PKGBUILD
[[ $pkgname == laserbridge-backend && $pkgver == "$(<VERSION)" ]]
[[ ${license[*]} == MIT && ${source[*]} == 'laserbridge LICENSE' ]]
[[ ${#sha256sums[@]} == 2 ]]
for i in 0 1; do
    file=${source[i]}
    [[ -f $file && ! -L $file && ${sha256sums[i]} =~ ^[a-f0-9]{64}$ ]]
    printf '%s  %s\n' "${sha256sums[i]}" "$file" | sha256sum --check --strict
done
package
backend=$pkgdir/usr/lib/cups/backend/laserbridge
notice=$pkgdir/usr/share/licenses/$pkgname/LICENSE
[[ $(find "$pkgdir" ! -type d -printf x) == xx ]]
for file in "$backend" "$notice"; do
    [[ -f $file && ! -L $file ]]
done
[[ $(stat -c %a "$backend") == 700 && $(stat -c %a "$notice") == 644 ]]
cmp -s laserbridge "$backend"
cmp -s LICENSE "$notice"
[[ $("$backend") == 'direct laserbridge:/1018 "HP LaserJet 1018" "HP LaserJet 1018 (LaserBridge)"' ]]
echo 'PASS staged package contents, modes and discovery'
