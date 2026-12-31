#!/usr/bin/env bash
# Run as an ordinary user. All network administration occurs in new namespaces.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
cd -- "$(dirname -- "$0")/.."
[[ $EUID -ne 0 ]] || exit 1
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --require-raw-rejection && $1 != --stock-mime && $1 != --isolated-queue && $1 != --raster-queue ) ]]; then
    echo 'Usage: bash tests/net03_lab.sh [--require-raw-rejection | --stock-mime | --isolated-queue | --raster-queue]' >&2
    exit 1
fi
if [[ ( ${1:-} == --isolated-queue || ${1:-} == --raster-queue ) && ( ! -x /usr/bin/gs || ! -x /usr/bin/foo2zjs ) ]]; then
    echo 'SKIP: isolated queue requires Ghostscript and foo2zjs'
    exit 77
fi
package=/var/cache/pacman/pkg/cups-2:2.4.21-1-x86_64.pkg.tar.zst
if [[ ! -f $package || -L $package || $(pacman -Q cups) != 'cups 2:2.4.21-1' ]]; then
    echo 'SKIP: matching Arch CUPS package required'
    exit 77
fi
sandbox=(bwrap --unshare-all)
identity=(/usr/bin/unshare --user --map-root-user --net)
if [[ ${1:-} == --raster-queue ]]; then
    # Keep subordinate IDs across the mount sandbox. Single-ID mappings
    # cannot enforce permissions between the two services.
    if ! unshare --user --map-auto --map-root-user \
            setpriv --reuid 1002 --regid 1002 --clear-groups true 2>/dev/null; then
        echo 'SKIP: subordinate UID and GID mappings required'
        exit 77
    fi
    sandbox=(unshare --user --map-auto --map-root-user bwrap
        --unshare-pid --unshare-ipc --unshare-net --unshare-uts
        --cap-add CAP_SYS_ADMIN --cap-add CAP_NET_ADMIN --cap-add CAP_SETUID
        --cap-add CAP_SETGID --cap-add CAP_CHOWN --cap-add CAP_FOWNER
        --cap-add CAP_DAC_OVERRIDE --cap-add CAP_KILL
        --ro-bind "$PWD/tests/a4-test.ps" /tests/a4-test.ps)
    identity=()
fi
exec timeout -k 3 90 "${sandbox[@]}" --die-with-parent --new-session \
    --hostname printlab --ro-bind /usr /usr --symlink usr/bin /bin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --dev /dev --proc /proc \
    --tmpfs /tmp --tmpfs /usr/lib/firmware --tmpfs /usr/lib/cups/backend \
    --dir /etc --dir /run --dir /sys --dir /var --ro-bind "$package" /cups.pkg \
    --ro-bind "$PWD/tests/net03" /tests/net03 --clearenv --setenv PATH /usr/bin:/bin \
    --setenv LC_ALL C --setenv HOME /tmp --setenv OPENSSL_CONF /dev/null \
    "${identity[@]}" /bin/bash /tests/net03/server.sh "$@"
