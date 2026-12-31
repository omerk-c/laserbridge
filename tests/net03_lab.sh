#!/usr/bin/env bash
# Run as an ordinary user. All network administration occurs in new namespaces.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
cd -- "$(dirname -- "$0")/.."
[[ $EUID -ne 0 ]] || exit 1
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --require-raw-rejection && $1 != --stock-mime && $1 != --isolated-queue ) ]]; then
    echo 'Usage: bash tests/net03_lab.sh [--require-raw-rejection | --stock-mime | --isolated-queue]' >&2
    exit 1
fi
if [[ ${1:-} == --isolated-queue && ( ! -x /usr/bin/gs || ! -x /usr/bin/foo2zjs ) ]]; then
    echo 'SKIP: isolated queue requires Ghostscript and foo2zjs'
    exit 77
fi
package=/var/cache/pacman/pkg/cups-2:2.4.21-1-x86_64.pkg.tar.zst
if [[ ! -f $package || -L $package || $(pacman -Q cups) != 'cups 2:2.4.21-1' ]]; then
    echo 'SKIP: matching Arch CUPS package required'
    exit 77
fi
exec timeout -k 3 90 bwrap --unshare-all --die-with-parent --new-session \
    --hostname printlab --ro-bind /usr /usr --symlink usr/bin /bin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc \
    --tmpfs /tmp --tmpfs /usr/lib/firmware --tmpfs /usr/lib/cups/backend \
    --dir /etc --dir /run --dir /sys --dir /var --ro-bind "$package" /cups.pkg \
    --ro-bind "$PWD/tests/net03" /tests/net03 --clearenv --setenv PATH /usr/bin:/bin \
    --setenv LC_ALL C --setenv HOME /tmp --setenv OPENSSL_CONF /dev/null \
    /usr/bin/unshare --user --map-root-user --net /bin/bash /tests/net03/server.sh "$@"
