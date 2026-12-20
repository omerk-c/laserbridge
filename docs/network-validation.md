# NET-01 | Implementation and release gates

This is the verification plan for the [sharing proposal](network-architecture.md).
The [baseline audit](net-01-audit.md) contains the reproducible v1.0.0
results. No controller, network policy or hardware support is delivered here.

## Test boundaries

1. **Offline.** Use synthetic queue and policy fixtures, fake local IPP,
   fake clocks and a sink with controlled failure points. No host sockets,
   USB devices, firmware, real jobs, network access or root privileges.
2. **Disposable lab.** Use a private server VM with the target CUPS build,
   an unrelated control queue and a fake backend. Isolate the approved
   link, a denied link and a separate client on each. No routes to the
   host LAN or Internet. Snapshot before each case. Exercise both address
   families independently, then together. Capture only sanitized assertions.
3. **Approved hardware.** Preserve an independently verified recovery
   path and local baseline first. Obtain explicit approval for each live
   configuration, service, firewall and hardware action. Stop on an
   uncertain transfer. Confirm output before retrying. Recheck local
   printing after withdrawal and rollback.

Record commit and package versions, fixture or client type, command,
expected and actual result, duration limit and redacted evidence for each
case. Never export raw IPP responses, spool contents, packet captures or
logs. An unmet precondition is BLOCKED. An observed mismatch is FAIL.
Unexecuted tests are NOT TESTED. PASS applies only to the stated scope.

## Acceptance matrix

| ID | Gate and expected evidence | NET-01 result |
| --- | --- | --- |
| A01 | Offline syntax, discovery, arguments, identity, firmware, stdin, file, failure cases and A4 nullpage. Rerun on every change. | PASS, 13/13 plus syntax and render. |
| A02 | Inspect and plan without writes or prompts. Reject malformed attributes, names, duplicate keys, injection strings, invalid CIDRs, wrong interfaces and non-admin writes. Compare state and command traces. | NOT TESTED, controller pending. |
| A03 | Apply twice and roll back twice in the lab. Second calls make zero writes. Compare local access, queue attributes, unrelated configuration bytes, modes, ACLs and labels. | NOT TESTED. |
| A04 | Simulate stale plans, external edits, symlink swaps, failed validation, full disk, timeout, service failure and interruption at every journal phase. Verify containment, conflict reporting and safe resume or rollback. | NOT TESTED. |
| A05 | Allowed IPv4 and IPv6 clients print only to the chosen resource. Deny excluded families, other links, guest clients, remote administration, class aliases, URI mismatches and cross-queue access. Repeat after reload and address change. | NOT TESTED. |
| A06 | Query attributes, validate and submit each format to a synthetic sink. Check status, privacy, copy count and conversion. Reject raw and unsupported data before USB. Include offline and stopped queues. | NOT TESTED, no scheduler contacted. |
| A07 | Check manual mode silence, opt-in publication, DNS-SD records, duplicate detection, cross-link silence and withdrawal after unshare, rollback and restart. | NOT TESTED. |
| A08 | Exercise unavailable device, changed identity, competing queues, true deadlines, reconnect, cancel and partial write. Verify bounded failure and no unapproved replay. | FAIL for changed identity in a fixture. Partial write stopped once. End-to-end recovery NOT TESTED. |
| A09 | Approved local 1018 print of the [A4 fixture](../tests/a4-test.ps) at actual size. Measure the 100 mm edge. Check physical multi-page count, order and scale. | NOT TESTED. |
| A10 | Separate Windows and Linux IPPS setup and physical output records for each tested client and format. Verify local printing still works. | NOT TESTED. |
| A11 | Three approved power cycles, host reboot and USB disconnect/reconnect. Check safe firmware handling, node changes, no duplicate output and local recovery. | NOT TESTED. |
| A12 | Verify clean native build, dependencies and package ownership. Test install, replace, unshare and uninstall in a disposable system. Preserve unmanaged files, existing queues and firmware. | BLOCKED on foo2zjs package dependency. Hashes, metadata and staging PASS. Installation NOT TESTED. |
| A13 | Inspect staged files and redacted test output for private identifiers, credentials, content, firmware and unrelated changes. Add canary checks to future log tests. | PASS for the NET-01 public diff and reported evidence only. Live logs NOT TESTED. |
| A14 | Require known trust anchor and matching identity. Deny expired, untrusted, changed or mismatched certificates and plaintext downgrade. Exercise planned renewal and disabled discovery. | NOT TESTED. No claim of encrypted interoperability. |

Use [ipptool](https://openprinting.github.io/cups/doc/man-ipptool.html)
in the lab to compare `operations-supported`, `document-format-supported`,
`printer-uri-supported`, `uri-security-supported`, authentication, media,
sides, copies and state reasons with actual behavior. For each supported
format check Validate-Job, Print-Job, sink output and job state separately
against the [IPP model](https://www.rfc-editor.org/rfc/rfc8011.html).
A response from a known-good control client distinguishes policy denials
from a dead service. Repeat negative tests with the same credentials from
the denied link. Verify [ippfind](https://openprinting.github.io/cups/doc/man-ippfind.html)
and Avahi observations on both links after cache expiry. Record residual
advertisements as failures.

## Next implementation boundary

NET-02 requires approval and its own branch from a freshly verified base.
Keep one reviewable PR and include fixture tests at each checkpoint.

1. `feat(net-02): inspect local queues through a read-only adapter`
   adds the CLI entry point, injectable IPP adapter, explicit local socket,
   minimal inventory, versioned redaction and bounded failure handling.
   Test disconnected, unavailable and hostile input cases first.
2. `feat(net-02): plan sharing for one trusted network and queue`
   adds a pure policy evaluator with deterministic before/after state,
   separate IPv4 and IPv6 decisions and refusal reasons. Include a queue
   already marked shared, unrelated shared destinations, unsafe defaults
   and inaccessible evidence. Complete A02.
3. `feat(net-02): guard apply and rollback with verified snapshots`
   adds a restricted transaction adapter and failure injection. Prove
   A03 and A04 in a disposable system, including service authorization
   and interrupted rollback. Keep network activation blocked outside a
   validated profile. Do not modify the existing USB backend in this PR.

## Release sequence

| Proposed target | Exit criteria |
| --- | --- |
| 1.1.0 candidate | NET-01 baseline, NET-02 controller, NET-03 isolated IPPS and DNS-SD with client setup, NET-04 security and regression gates, NET-05 native package and approved physical evidence. Resolve identity and recovery failures before enabling the affected path. |
| 1.1.0 stable | Review A01–A14 on the release commit. Require physical print and rollback evidence, tested client scope and no outstanding safety blockers. A successful mock run is insufficient. |
| 1.2 | NET-06 validates each additional profile, device binding, queue isolation, firmware lifecycle and recovery independently. Unknown models remain unsupported. |
| 1.3 | NET-07 evaluates mobile clients and an optional local management interface under a separate authentication and CSRF review. |
| 1.4 and 2.0 | NET-08 expands trust management, authentication, reproducible packaging and recovery. Require per-distribution and ARM evidence for wider support. |

For NET-04, run syntax, lint, offline tests, redaction checks and supported
packaging checks in CI. Pin reviewed actions by immutable commit. Keep
privileged lab tests separate from untrusted PRs and enforce time limits.
No unrestricted self-hosted runner or secrets for untrusted code. Treat
hardware and packaging as explicit gates. Record skipped jobs. Make no
AirPrint, Mopria or driverless compatibility claim from discovery alone.
