# NET-01 | LaserBridge 1.0.0 source audit

The current backend transports rendered bytes to one USB printer. It does
not implement network printing or enforce a network access policy. Keep
the working local queue intact. Sharing it adds a path from remote input
to filters and a privileged backend, so it needs a separate safety review.

## Verified baseline

On 2026-12-21 the default branch `main`, `origin/main` and the lightweight
`v1.0.0` tag resolved to
[143d51ab7ceb7449889cff2ea2af9df336f85bad](https://github.com/omerk-c/laserbridge/commit/143d51ab7ceb7449889cff2ea2af9df336f85bad).
The [GitHub release](https://github.com/omerk-c/laserbridge/releases/tag/v1.0.0)
was a prerelease with no attached assets. `VERSION`, the changelog and
`PKGBUILD` agree on 1.0.0 (package release 1). The clean checkout contained
15 tracked files, two commits and an MIT [license](../LICENSE). No firmware
or bundled filter was present. Firmware and filter licenses are separate.

Git and GitHub checks covered `git ls-remote --symref origin`, `git status -sb`,
`git fsck --full`, `git ls-files -s`, the tag diff and the release, branch,
rules, workflows and checks APIs. No active main rules, branch protection,
PR template, Actions workflow or checks on the base were reported. Require
review before merging and recheck repository settings at PR time.

## Execution path and findings

Line numbers refer to the baseline above. Priorities describe the impact
on a sharing decision. These observations do not establish a remote exploit
or describe the state of any live installation.

| Priority | Source and observation | Consequence and decision |
| --- | --- | --- |
| High | [Backend](../laserbridge) 1–20 and 75–88, [installer](../tools/install.sh) 38, [recipe](../PKGBUILD) 13. Mode 0700 makes CUPS run the backend as root. Five or six arguments select stdin or a scheduler-supplied file. PATH is fixed, expansions are quoted and options are not evaluated. | Preserve the scheduler boundary. Never map a client argument to a local filename. Check trusted ownership of code, firmware and parent directories. Restrict accepted formats and test the actual filter chain before network use. |
| High | Backend 22–55 selects the first character node matching USB IDs `03f0:4117`, then checks a model substring. No per-device lock or stable device binding exists. | Two queues or two matching devices can misdirect writes or contend. Limit the first supported setup to a single unambiguous device and exclusive queue. Recheck binding after reconnect and before writing in future backend work. |
| High | Backend 57–73 checks only a nonempty firmware file, waits ten seconds after transfer and checks only `FWVER:` on the same path. | A marker cannot prove authenticity or continued identity. A changed node can fail or receive data for another device. Require trusted provisioning, bounded rediscovery and identity verification. Block ambiguous recovery. |
| High | Backend 8–11, 46–52 and 77–88. No device returns 6 before transfer. A failed transfer returns 4 even if bytes reached USB. There is no byte ledger, explicit cancellation handler or side-channel implementation. | Distinguish absent device, stopped queue and uncertain output. After a possible partial write, require operator reconciliation before replay. Test signal propagation, queue policy and cancellation with a fake sink first. |
| Medium | Backend 13–18 and 75–88. Discovery always prints the model URI. The copies argument is ignored and the data stream is written once. | Discovery cannot establish readiness. Verify copy handling across the client, scheduler and filters before promising counts. Success means transfer only. |
| Medium | Installer 15–40 and [remover](../tools/uninstall.sh) 11–19 check the final symlink and compare contents. Replacement makes a mode 0600 backup. [README](../README.md) 32 and 73 also show direct installation and removal. | Neither content equality nor the direct commands establish package ownership. Separate checks and writes allow drift. Keep these tools out of share/unshare. Require ownership checks and reversible writes for future installation work. |
| Medium | [Test wrapper](../tools/test.sh) 13 runs [diagnostics](../tools/diagnose.sh) 16–33, including sysfs, device, firmware and CUPS probes. It trusts the exit code of `lpstat -r`. | The wrapper can contact a configured server. Run it only in isolation for offline CI. Require a real, bounded local IPP response before reporting scheduler health. |
| Medium | [Tests](../tests/test_backend.py) 37–71 rewrite literal strings in a temporary backend. The timeout stub executes its command immediately and the normal failure stub writes no bytes. | Assert all substitutions before executing fixtures and isolate devices even if the source changes. Cover real deadlines, competing jobs, short writes and repeated recovery separately. |

The backend bounds device ID calls at 15 seconds, firmware at 30 and data
at 300, with kill grace periods of 2, 3 and 3 seconds respectively. Module
loading and enumeration have no equivalent overall deadline. The
[CUPS backend contract](https://man.archlinux.org/man/backend.7.en) and
installed `cups/backend.h` map 0 to transfer success, 1 to failure subject to
the error policy, 4 to stop and 6 to retry later. An invalid argument
count returns 1. There is no automatic second write in the script.

## Reproduction and results

Unprivileged x86-64 Linux, Bash 5.3.20, Python 3.14.10, Ghostscript 10.08.1,
CUPS 2.4.21 and makepkg 7.1.0. Review the fixture substitutions first.
Use a disposable environment with no host devices, scheduler socket,
network, real firmware, user settings or print spool. Run from the
verified source root with a clean environment.

```sh
set -eu
for file in laserbridge tools/*.sh PKGBUILD; do bash -n "$file"; done
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=nullpage tests/a4-test.ps
for file in tools/install.sh tools/uninstall.sh tools/diagnose.sh; do
    bash "$file" --help
done
```

| Result | Check | Evidence and limit |
| --- | --- | --- |
| PASS | A01 commands above | Six syntax checks, 13/13 tests, A4 nullpage render and three help paths exited 0. No physical output was requested. |
| PASS | `timeout 60s bash tools/test.sh` under Bubblewrap with separate namespaces, empty sysfs and runtime directories, private devices and masked firmware/backend directories | Exit 0, 13 tests passed. Diagnostics only saw the sandbox. |
| FAIL | Scheduler health inference in the same sandbox with `CUPS_SERVER` set to a nonexistent socket | `lpstat -r` reported a stopped scheduler with exit 0. The diagnostic reported a successful query. This cannot establish readiness. |
| PASS | `makepkg --verifysource` and `makepkg --printsrcinfo` in a disposable copy | Both SHA-256 inputs matched. Generated metadata reported 1.0.0-1 and the foo2zjs dependency. |
| PASS | Run the reviewed `package()` with the source root as `srcdir` and an empty temporary `pkgdir` | Exactly two files matched the source bytes, backend mode 0700 and license mode 0644. Ownership on installation remains unverified. |
| BLOCKED | Native unprivileged `makepkg --noconfirm --cleanbuild` | Exit 8. The package manager could not satisfy `foo2zjs`. The presence of executable tools alone does not satisfy that dependency. No dependencies installed or bypassed. |
| NOT TESTED | Scheduler configuration, remote access, filter output, installation, AUR, physical printing and recovery | No live queue, service, firewall, firmware or device changes. These require separate validation. |

Additional one-off observations used the existing `BackendTests` temporary
fixture in the sandbox. Recreate each in a fresh fixture. These are
characterizations of 1.0.0, outside the 13 regression tests.

| Fixture variation | Observed outcome |
| --- | --- |
| Supply a file and copies argument 2 | One payload recorded, exit 0. The upstream copy path was outside the fixture. |
| Add a second matching node under the mock device directory and record the output target | First node selected, exit 0. |
| Return the expected model before loading and a different model with a firmware marker afterwards | Both firmware and payload recorded, exit 0. The identity change went undetected. |
| Have the transfer stub record one synthetic byte and fail on a ready printer | One write, exit 4. Scheduler retry and cancellation were outside the fixture. |

For packaging follow-up, verify a maintained dependency provider, licensed
sources, versioned archives, checksums, generated metadata, lint and a clean
native build. Test ownership conflicts before considering publication.
Keep the MIT terms and exclude vendor firmware, local configuration and logs.
