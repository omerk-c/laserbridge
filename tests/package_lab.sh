#!/usr/bin/env bash
# A12. Disposable Arch package transactions with metadata-only dependencies.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
cd -- "$(dirname -- "$0")/.."
[[ $EUID != 0 ]] || { echo 'Run the launcher as an ordinary user.' >&2; exit 1; }
for tool in bwrap unshare makepkg fakeroot pacman bsdtar zstd; do
    command -v "$tool" >/dev/null || { echo "SKIP missing $tool"; exit 77; }
done
[[ $(uname -m) == x86_64 && -e /etc/arch-release ]] || exit 77
# Only the private mount tree is visible to the namespace-local package manager.
exec timeout -k 5s 90s bwrap --unshare-all --die-with-parent --new-session \
    --hostname pkgtest --ro-bind /usr /usr --symlink usr/bin /bin \
    --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /sbin \
    --proc /proc --dev /dev --tmpfs /tmp --dir /etc --dir /var --dir /run --dir /sys \
    --tmpfs /usr/lib/cups/backend --tmpfs /usr/lib/firmware \
    --tmpfs /usr/share/licenses --tmpfs /usr/share/libalpm/hooks \
    --ro-bind "$PWD/PKGBUILD" /source/PKGBUILD --ro-bind "$PWD/LICENSE" /source/LICENSE \
    --ro-bind "$PWD/laserbridge" /source/laserbridge --ro-bind "$PWD/tools" /source/tools \
    --ro-bind "$PWD/VERSION" /source/VERSION --chdir /tmp --clearenv \
    --setenv HOME /tmp --setenv LC_ALL C --setenv PATH /usr/bin:/bin \
    --setenv SOURCE_DATE_EPOCH 1704067200 \
    /usr/bin/unshare --user --map-root-user /bin/bash -se <<'LAB'
set -euo pipefail
trap 'echo "FAIL A12 at isolated script line $LINENO" >&2' ERR
umask 022
[[ $(hostname) == pkgtest && ! -e /etc/passwd && ! -e /var/lib/pacman ]]
mkdir -p /etc/cups /var/lib/pacman /var/cache/pacman/pkg /var/log /tmp/build /usr/lib/firmware/hp
printf 'root:x:0:0::/tmp:/bin/false\nbuilder:x:1000:1000::/tmp:/bin/false\n' >/etc/passwd
printf 'root:x:0:\nbuilder:x:1000:\n' >/etc/group
printf '[options]\nArchitecture = auto\nLocalFileSigLevel = Optional\n' >/etc/pacman.conf
cat >/etc/makepkg.conf <<'CONF'
CARCH=x86_64
CHOST=x86_64-pc-linux-gnu
PKGEXT=.pkg.tar.zst
SRCEXT=.src.tar.gz
COMPRESSZST=(zstd -c -q)
BUILDENV=(!distcc !color !ccache !check !sign)
OPTIONS=(!strip !debug !lto)
INTEGRITY_CHECK=(sha256)
CONF
backend=/usr/lib/cups/backend/laserbridge
license=/usr/share/licenses/laserbridge-backend/LICENSE
firmware=/usr/lib/firmware/hp/sihp1018.dl
printf 'opaque fixture\n' >"$firmware"
printf 'queue fixture\n' >/etc/cups/printers.conf
printf 'unrelated fixture\n' >/usr/lib/cups/backend/other
sha256sum "$firmware" /etc/cups/printers.conf /usr/lib/cups/backend/other >/tmp/sentinels

# Supply no driver, code or firmware. This private package exercises dependency
# resolution and file ownership only. It cannot validate the runtime stack.
cat >.PKGINFO <<'INFO'
pkgname = lab-dependencies
pkgver = 1-1
pkgdesc = Synthetic dependency metadata
arch = any
provides = bash
provides = cups
provides = coreutils
provides = util-linux
provides = kmod
provides = systemd
provides = foo2zjs
INFO
bsdtar -cf fixture.pkg.tar .PKGINFO
pacman -U --noconfirm fixture.pkg.tar >/tmp/provider.log 2>&1
build() {
    unshare --user --map-user=1000 --map-group=1000 makepkg "$@"
}
# makepkg records both absolute directories in .BUILDINFO. Recreate the
# same path with fresh sources, different mtimes and no previous output.
build_package() {
    cd /tmp/build
    cp /source/{PKGBUILD,LICENSE,laserbridge} .
    touch -d "@$1" PKGBUILD LICENSE laserbridge
    build --verifysource >verify.log 2>&1
    build --printsrcinfo >metadata 2>metadata.log
    grep -Eq '^[[:space:]]*depends = foo2zjs$' metadata
    grep -Eq '^[[:space:]]*license = MIT$' metadata
    grep -Fqx "$(printf '\tpkgver = %s' "$(</source/VERSION)")" metadata
    build --noconfirm --cleanbuild >build.log 2>&1
    local packages=(laserbridge-backend-*.pkg.tar.zst)
    [[ ${#packages[@]} == 1 && -f ${packages[0]} ]]
    pkg=${packages[0]}
    bsdtar -xOf "$pkg" .PKGINFO | grep -Fx "builddate = $SOURCE_DATE_EPOCH" >/dev/null
}
build_package 1704153600
first_pkg=$pkg
cd /tmp
mv build first
mkdir build
build_package 1735689600
[[ $pkg == "$first_pkg" ]]
cmp -s /tmp/first/metadata metadata
cmp -s "/tmp/first/$pkg" "$pkg" || { echo 'FAIL package bytes differ'; exit 1; }
echo 'PASS nonroot makepkg, checksums and source metadata with synthetic dependencies'
echo 'PASS identical source metadata and compressed archives across two clean builds'
pacman -Qlpq "$pkg" | grep -v '/$' | sort >contents
printf '%s\n' "$backend" "$license" | diff -u - contents

printf 'unmanaged\n' >"$backend"
bash /source/tools/check-ownership.sh "$backend"
if bash /source/tools/install.sh >manual.log 2>&1; then exit 1; fi
grep -Fq 'Different backend already exists' manual.log
if pacman -U --noconfirm "$pkg" >collision.log 2>&1; then exit 1; fi
grep -Fq 'exists in filesystem' collision.log
[[ $(<"$backend") == unmanaged && ! -e $license ]]
mv "$backend" /tmp/unmanaged
echo 'PASS unmanaged destination preserved'
pacman -U --noconfirm "$pkg" >install.log 2>&1
[[ $(pacman -Qqo -- "$backend") == laserbridge-backend ]]
[[ $(stat -c %u:%g:%a "$backend") == 0:0:700 ]]
[[ $(stat -c %u:%g:%a "$license") == 0:0:644 ]]
cmp -s /source/laserbridge "$backend"
cmp -s /source/LICENSE "$license"
for action in install uninstall; do
    args=()
    if [[ $action == install ]]; then args=(--replace); fi
    if bash "/source/tools/$action.sh" "${args[@]}" >manual.log 2>&1; then exit 1; fi
    grep -Fq 'belongs to a package' manual.log
    cmp -s /source/laserbridge "$backend"
done
mv "$backend" /tmp/missing
if bash /source/tools/check-ownership.sh "$backend" >manual.log 2>&1; then exit 1; fi
grep -Fq 'belongs to a package' manual.log
mv /tmp/missing "$backend"
echo 'PASS package ownership, contents, modes and manual tool refusal'
pacman -R --noconfirm laserbridge-backend >remove.log 2>&1
[[ ! -e $backend && ! -e $license ]]
sha256sum --check --status /tmp/sentinels
echo 'PASS removal preserved fixture queue, firmware marker and unrelated backend'
LAB
