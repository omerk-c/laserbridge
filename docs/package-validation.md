# NET-05 | Arch package validation

**Status — installation on a working system is unverified.** The
isolated package transaction passed with synthetic dependencies. Keep
the existing backend and queue intact. No AUR publication or release
candidate is part of this test.

## Check ownership before choosing an installation method

On Arch, inspect the intended destination and dependency resolution with
read-only commands. The paths below assume the default CUPS ServerBin.
Keep local results private.

```sh
pacman -Qo -- /usr/lib/cups/backend/laserbridge
pacman -T bash cups coreutils util-linux kmod systemd foo2zjs
```

- If a package owns the destination, stop. This applies even when the
  file is missing or its bytes match the checkout. Inspect the owner's
  upgrades and conflicts in a separate environment. Avoid forced file
  replacement, dependency removal and automatic queue migration.
- If the destination is unmanaged, keep a verified backup and preserve
  any existing working installation. A package transaction should refuse
  an existing unmanaged file. Manual replacement requires a separate
  decision. The manual guard also rejects ambiguous ownership results,
  symlinks and non-regular destinations. Serialize all administrative work.
  The preflight and write are separate operations. A concurrent writer
  could still change the destination.
- A tool on PATH can belong to a distribution-specific package. Check
  whether the [pacman dependency test](https://man.archlinux.org/man/pacman.8.en)
  actually succeeds. A provider must satisfy the declared dependency.
  Review its sources, firmware licensing, filter and PPD compatibility
  and conflicts separately before testing a real installation.

The manual guard targets pacman systems. It does not establish ownership
for other package managers. The package recipe installs only the backend
and MIT license. Its local sources are tied to their SHA-256 values.
Versioned release sources and a real provider remain publication gates.

## Reproduce A12

Use an ordinary account on Arch x86-64 with nested user namespaces,
Bubblewrap, util-linux, libarchive, pacman, base-devel, Bash and zstd.
Run from a reviewed checkout. The launcher exits 77 on unsupported
platforms or missing primary tools and has a 90-second deadline.

```sh
python3 -B -m unittest discover -s tests -v
bash tests/package_lab.sh
```

The [lab](../tests/package_lab.sh) exposes the tools read-only and masks
the host backend, firmware and package hooks. Its configuration, package
database, build directory and installation destinations are temporary.
A namespace-local administrator handles only the disposable database.
A separate unprivileged identity runs [makepkg](https://man.archlinux.org/man/makepkg.8.en)
for source verification, generated source metadata and two clean builds.
The lab fixes `SOURCE_DATE_EPOCH` at 1704067200, varies the source file
timestamps and recreates the same absolute build path because makepkg
records paths in `.BUILDINFO`. The second build starts in an empty
directory. It must produce identical metadata and compressed package
bytes before any package installation test. The fixture epoch is a test
constant. For release builds record the actual source revision timestamp,
toolchain, package database and build path.
The only provider is a metadata fixture covering the declared dependencies. Local
unsigned packages are accepted only inside the private lab. No artifact
is retained for deployment.

| Check | Result in the isolated Arch lab |
| --- | --- |
| Source and package | PASS. Checksums, version, MIT marker and filter dependency checked. The archive contained exactly the backend and license as files. |
| Repeat build | PASS. The source metadata, archive name and complete compressed archive matched with different source timestamps in the same isolated environment. |
| Collision | PASS. The default manual install and pacman refused to overwrite an unmanaged file. |
| Installation | PASS. Owner recorded, bytes matched, namespace UID/GID 0 and modes 0700 and 0644 verified. |
| Manual tools | PASS. Replacement and removal of the managed file were blocked. Ownership remained detectable after moving the file aside. |
| Removal | PASS. Both owned files disappeared. Synthetic queue, firmware sentinel and unrelated backend checksums were unchanged. |
| Runtime dependencies | BLOCKED. Test a real provider, package hooks and migration in a disposable system before any deployment. |

An additional namcap 3.6.0 review produced warnings for missing maintainer
metadata, the intentionally restricted backend mode and dependencies in
the synthetic database. Recheck dependency warnings with actual packages.
Do not relax permissions or drop dependencies to silence those warnings.

## Next gate

For a real package test, use a disposable Arch installation with reviewed
dependencies. Repeat the ownership and collision checks, verify package
integrity and confirm queue preservation after removal. Stop on conflicts.
Follow the [physical checklist](TESTING.md) only with separate approval.
The stock MIME finding in the [network lab](network-clients.md) still
blocks network printing and release.
