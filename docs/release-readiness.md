# NET-08 | Release readiness

**Release blocked.** Stock CUPS 2.4.21 accepted raw validation on both
address families. Physical output, recovery and real client compatibility
still need evidence. Keep network activation disabled.

## Coverage by environment

| Platform | Automated scope | Remaining checks |
| --- | --- | --- |
| Arch-based x86-64 lab | Offline suite, real CUPS in private namespaces, IPPS, optional authentication, DNS-SD, clean package rebuilds and removal with synthetic dependencies | Real print stack, ownership migration, package hooks and physical acceptance |
| Ubuntu 24.04 x86-64 and ARM64 | Native hosted runners, architecture check, shell syntax, unit tests, staging and discovery. ShellCheck runs on x86-64. | Distribution CUPS, USB, service integration and firmware |
| Debian 12 x86-64 and ARM64 | Pinned Python 3.13 slim Bookworm container on each native runner, no network during tests, read-only source, temporary staging and discovery | Full-system integration, native Debian packaging and hardware |

Check both jobs for the intended commit in [the workflow](../.github/workflows/checks.yml).
The Debian step verifies the distribution major version and machine type.
The Python image is pinned by its multi-platform index digest. Refresh it
through review and verify both architectures. The hosted runner labels
are documented by [GitHub](https://docs.github.com/en/actions/reference/runners/github-hosted-runners).
Ghostscript rendering is optional where the executable is absent. Record
all skips. Passing the matrix establishes only the tested scope.

## Reproduce the local gates

Use the pinned Arch fixtures and prerequisites in the
[network lab](network-clients.md) and [package lab](package-validation.md).
Run the commands separately and retain the exact revision, tool versions,
exit codes and sanitized results. Keep print data, credentials and system
identifiers private.

```sh
bash tools/test.sh
bash tools/check-package.sh
bash tests/package_lab.sh
bash tests/cups_lab.sh
bash tests/net03_lab.sh --require-raw-rejection
bash tests/net03_lab.sh --stock-mime
bash tests/net03_lab.sh --isolated-queue
bash tests/net03_lab.sh --raster-queue
```

The restricted scheduler must reject raw validation and complete the
filtered PostScript tests. The stock control currently exits 2. A skipped
fixture (77), a timeout or an unexpected failure leaves that gate open.
Changing a working scheduler's global MIME database can disrupt other
queues. The [isolated queue experiment](queue-isolation.md) requires
Ghostscript and foo2zjs. It verifies the route to a separate local
scheduler for one fixed page. The [raster lab](raster-validation.md)
requires subordinate IDs and checks variable pixels and replay of the
same job ID across an ingress restart. General client documents and physical
output remain unverified.

## Trust and authorization

- Provision a CA and expected endpoint identity over a trusted channel.
  Validate issuer, validity and host on every client. Where the client
  pins an exact certificate, approve replacements independently and test
  the transition before withdrawing the old certificate. Recheck the
  installed trust store after restart. [CUPS TLS guidance](https://openprinting.github.io/cups/doc/encryption.html)
- The lab checks both IP families, hostname mismatch, unknown issuer,
  offline expiry and renewal under the same issuer. It uses a short-lived
  identity to test Basic authentication over TLS with the existing CUPS
  policy mechanism. It verifies an authentication challenge, successful
  validation and denial of job listing. The temporary account exercises
  the fixture's PAM configuration. A production identity provider and
  end-to-end authenticated printing require separate acceptance.
  [CUPS operation policies](https://openprinting.github.io/cups/doc/policies.html)
- On a trust or access failure, stop remote testing. Withdraw the operation
  policy before discovery and verify denial from both networks. Reconcile
  any in-flight work before retrying. Keep the last known good certificate
  only if it remains valid and uncompromised. Revoke compromised identities
  through the issuing authority.

## Release decision

Require actual queue-specific format handling and filter output, including
the stock control, before enabling any production network path. Validate
Windows, Linux and [mobile clients](mobile-validation.md) independently.
Complete the [physical checklist](TESTING.md), including the 100 mm
reference, page order, disconnect and reboot. Verify rollback and repeat
the package checks with reviewed runtime dependencies. Compare independently
built archives from a recorded release environment. This repository's
repeat-build test controls timestamps within one lab environment.
Tagging, publication and certification each require their own evidence.
