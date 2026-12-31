#!/usr/bin/env bash
# Read-only precondition for the manual installer and remover on Arch.
set -euo pipefail
export LC_ALL=C
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
refuse() {
  echo 'Cannot establish an unmanaged backend location. Check package ownership.' >&2
  exit 1
}
[[ $# == 1 && $1 == /*/backend/laserbridge ]] || refuse
dest=$1
[[ -d ${dest%/*} && ! -L $dest && ( ! -e $dest || -f $dest ) ]] || refuse
[[ $(realpath -m -- "$dest") == "$dest" ]] || refuse
if ! command -v pacman >/dev/null; then
  [[ ! -e /etc/arch-release && ! -d /var/lib/pacman/local ]] || refuse
  exit 0
fi
# Missing or unreadable package databases must not look like an unowned file.
pacman -Qq >/dev/null 2>&1 || refuse
if result=$(pacman -Qqo -- "$dest" 2>&1); then
  echo 'Backend path belongs to a package. Use its package manager.' >&2
  exit 1
else
  rc=$?
fi
# Also query missing files. A package may still own their paths.
[[ $rc == 1 && $result == "error: No package owns $dest" ]] || refuse
