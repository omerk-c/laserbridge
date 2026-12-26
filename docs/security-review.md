# NET-04 | Security review and regression gates

**Keep network activation disabled.** The isolated scheduler rejected raw
validation only with a private MIME database. The distribution profile
still accepts it. No shared-host configuration change is proposed.
The [controller](controller.md) still requires a disconnected, socket-only
environment for staging. No backend installation or queue change is part
of this review.

## Scope and reproduction

The baseline is the NET-03 merge `f015fc6`. Network fixtures changed in
`fd2f602` and USB and recovery regressions in `3fbf3e9`. Local runs used
x86-64 Linux, Bash 5.3, Python 3.14, Ghostscript 10.08, CUPS 2.4.21,
pycups 2.0.4, Avahi 0.9rc5 and Bubblewrap 0.13.1. All documents, devices,
keys, networks and queues in these tests are synthetic.

Use an ordinary account in a disposable environment. Review the package
recipe before staging since it executes shell code. The [client guide](network-clients.md)
lists the pinned Arch package and namespace requirements for the two
scheduler labs. Run the last command separately to observe the stock
profile failure. Never send a raw job to test rejection.

```sh
timeout -k 5s 90s bash tools/test.sh
timeout -k 5s 30s bash tools/check-package.sh
bash tests/cups_lab.sh
bash tests/net03_lab.sh --require-raw-rejection
bash tests/net03_lab.sh --stock-mime
```

| Gate | Local result | Evidence and limits |
| --- | --- | --- |
| A01, A02 | PASS | 51 offline tests across all suites, shell syntax and A4 nullpage render. Invalid requests, non-admin staging and conflicting queues refused. |
| A03, A04 | PASS in fixtures | Repeated stage and restore preserved the control queue. A changed journal during preparation prevented rollback. A failed final rename after IPP left the pending phase intact and blocked replay. |
| A05, A13 | PASS in fixtures | IPv4 and IPv6 policy checks below. The synthetic title reached the backend and was absent from the tested HTTP responses and scheduler warning log. Stub diagnostics stayed out of backend output. |
| A06 | PASS restricted, FAIL stock | Exit 0 versus 2 in strict runs. Both families rejected an unknown format and delivered exactly one filtered PostScript page each. Only Validate-Job was used for raw. |
| A07, A14 | PASS in scope | IPv4 DNS-SD publication, isolation and withdrawal. TLS checks include unknown issuer, wrong name, plaintext refusal and offline expiry. IPv6 multicast and renewal remain untested. |
| A08 | PASS in fixtures, BLOCKED for deployment | Changed targets stopped before the payload. Interrupted transfers stopped after one synthetic byte. No physical identity or scheduler cancellation guarantee. |
| A09–A11 | NOT TESTED | No physical printer, production filters, Windows setup, client print, reboot or power cycle. |
| A12 | PASS staging, BLOCKED native | Backend and MIT license hashes, modes 0700 and 0644, contents and discovery verified. Native installation, package ownership and removal need a separate disposable Arch system. |

## Authorization and data handling

The isolated server combines the exact queue location with a named
[CUPS operation policy](https://openprinting.github.io/cups/doc/policies.html).
Only Get-Printer-Attributes, Validate-Job and Print-Job are available from
the selected test subnets. Remote Get-Jobs, Get-Job-Attributes for the
completed job, Create-Job, Pause-Printer and validation targeting the
other queue returned HTTP 403. The excluded client also received 403.
A local socket observer counts jobs and verifies completion. Remote
ownership, multi-step clients and cancellation require separate design.

During testing, turning off sharing while leaving the network policy
assigned withdrew discovery but still allowed Validate-Job. No job was
submitted in that state. The fixture now restores the local policy first
and requires HTTP 403 before sharing and after withdrawal on both address
families. Check authorization independently of DNS-SD. No host firewall
or future address-change behavior was tested.

The fixture changes [DataDir](https://openprinting.github.io/cups/doc/man-cups-files.conf.html)
for a dedicated scheduler. This setting affects the whole instance.
Applying it to a working scheduler could disrupt other queues and filters.
Require evidence for actual queue-specific format enforcement, alternate
input paths, conversion, resource bounds and supported client formats
before enabling a network listener. The private title check covers one
marker, selected responses and one log level. Access and page logs are
disabled in the lab. Spool retention and other system logs need review.

## USB and failure recovery

The backend checks the model field again after firmware loading, rejects
symlink nodes and rechecks the USB parent and vendor/product IDs before
transfers. The [original changed-model failure](net-01-audit.md) now
stops with exit 4. Tests cover conflicting fields, a changed parent with
matching IDs, product changes, unplug, interrupted wait and reconnect on
a separate invocation. The stricter model parser may reject previously
accepted descriptor variants. Verify the real device before installation.

The writer fixtures simulate failure, termination of the writer and a
stall under a shortened real coreutils timeout. The timeout returned 124
and the backend returned 4 without replay. A missing device before transfer
still returns 6. The first-match selection, lack of exclusive locking,
same-port replacement by an identical model, descriptor authenticity
and the interval between checking and opening a node remain risks.
The firmware marker proves neither provenance nor device identity.
Reconcile possible partial output manually before retrying. Follow
[transaction recovery](controller.md#recovery) for ambiguous IPP changes.

## CI and rollback

The [workflow](../.github/workflows/checks.yml) runs on GitHub-hosted
Ubuntu for main pushes and pull requests. It uses read-only contents,
a [pinned checkout action](https://docs.github.com/en/actions/reference/security/secure-use),
no persisted credentials and bounded tests. It checks filenames, syntax,
ShellCheck warnings, offline regressions and temporary package staging.
The filename check complements manual review of the public diff.
Ghostscript is skipped when unavailable. Both Arch labs remain separate
because they require nested namespaces and a matching cached scheduler.
Hosted CI results must be checked on the PR. No physical test runs in CI.

The labs disappear on exit. The package check uses a temporary directory.
For a source rollback, revert the NET-04 changes together on a review
branch, including the matching recipe hash. A rollback restores the earlier
identity limitation. Keep network activation disabled throughout.
