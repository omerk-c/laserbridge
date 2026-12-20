# NET-01 | Sharing a local LaserBridge queue

**Proposed design for CUPS 2.4 on Arch-based Linux.** No sharing feature
ships in this change. Start with one working, explicitly selected 1018
queue on an always-on host. A client addresses that host. The USB printer
keeps its existing device URI and needs no IP address.

Read the [source audit](net-01-audit.md) for the baseline and the
[validation plan](network-validation.md) for implementation and release gates.

```text
client -> IPPS -> host cupsd -> selected queue -> PPD / Foomatic / foo2zjs
                                                       |
                                                LaserBridge -> USB

client <- optional DNS-SD via Avahi <- CUPS
operator -> laserbridgectl -> local CUPS socket and guarded configuration adapter
```

## ADR 1 | Retain the local rendering pipeline

The server must convert accepted client formats into device-ready bytes.
Leave the PPD, filters, backend, firmware source, local socket and queue
defaults intact. Do not convert the server queue to raw or replace its
driver with an IPP Everywhere model. No custom protocol, port 9100 service,
privileged HTTP service, router automation, telemetry or driver download.

Separate printer attributes, accepted jobs, successful USB transfer and
physical output in status reports. Validate PDF, PWG Raster and other
client formats individually against advertised attributes and the actual
conversion path. Reject raw pass-through, URI fetching and unverified
formats. If the installed stack cannot enforce this, block activation.
An offline or ambiguous device and an unresolved partial transfer need
operator attention. Never replay an uncertain submission automatically.
The current backend cannot detect every identity change after firmware
loading. Keep the affected path disabled for remote jobs until A08 passes.

## ADR 2 | Constrain every path into CUPS

The trust boundary includes untrusted clients on an approved link, other
networks on the same host, local unprivileged callers, discovery peers and
USB devices. A subnet limits reachability. It grants no user identity.
Assume a trusted host administrator, maintained CUPS and filter packages,
and an independently enforced ingress policy. Decline sharing on hosts
where these conditions cannot be established.

| Control | Required state before activation |
| --- | --- |
| Queue | Resolve one existing local queue, its policy, sharing flag, class membership and backend. Reject remote, implicit, duplicate, raw, ambiguous or concurrently managed destinations. Inventory all other queues, aliases and classes. No new access to any of them, including future default-shared queues. |
| Listener | Preserve local endpoints. Accept only specific approved host addresses on TCP 631. Inspect effective sockets, including service manager activation. Refuse wildcard `Port`, wildcard `Listen`, unexpected listeners and wildcard `ServerAlias`. A bind address alone cannot restrict the incoming interface. |
| Ingress | Require an explicit interface, local address and directly connected source CIDR per family. Verify an existing firewall enforces the intersection and denies other ingress. Unknown rules, routing, forwarding or address drift block activation. No firewall edits, WAN, UPnP, VPN or guest-network expansion. |
| IP families | Start with both families denied remotely. Approve each separately. For IPv4-only plans verify IPv6 remains closed, including dual-stack sockets, link-local paths and IPv4-mapped traffic. Reject unspecified, multicast, mapped, link-local or default-route input and scopes wider than the selected link. |
| HTTP paths | Keep remote access denied by default, including the root, administration, configuration, logs, web UI, PPD downloads, jobs, classes and other printers. Permit only required IPP requests for the selected printer resource. Preserve stricter local rules. No broad `@LOCAL`, `Allow all` or `Satisfy any` shortcut. |
| IPP operations | Combine path rules with a named destination `Policy` and `Limit` rules. Start with Get-Printer-Attributes, Validate-Job and Print-Job only. Deny other remote operations by default. Check both request resource and target URI, including mismatches. Allow multi-step submission, own-job status or cancel only after proving ownership enforcement and isolation. Keep administration local. |
| Resource limits | Check request size, connection, spool and queue limits, logging and retention. Protect job and subscription attributes. Block unbounded or unverified resource use without silently changing global defaults. |

The [scheduler configuration](https://openprinting.github.io/cups/doc/man-cupsd.conf.html),
[operation policies](https://openprinting.github.io/cups/doc/policies.html)
and [destination settings](https://openprinting.github.io/cups/doc/man-lpadmin.html)
work together. `printer-is-shared` can already be true on a local-only
server. Adding a listener or enabling browsing can affect many destinations.
A true flag alone neither authorizes sharing nor proves network access.
Never toggle global sharing as a shortcut.
[Widening access](https://openprinting.github.io/cups/doc/security.html)
requires proof of the effective denial cases in A05, including after reload.

For example, consider two local queues already marked shared on a host
listening only on loopback. Adding a LAN listener with a general subnet
allow rule could expose both. The plan must return a conflict unless the
second queue stays inaccessible and undiscoverable. Do not silently clear
its share flag. Require durable interface restrictions that still hold
after reboot, link loss and address reassignment. Discovery must also
stay within scope when another interface appears.

## ADR 3 | Require verified transport and make discovery optional

Use a manual `ipps://<verified-host>:631/printers/<queue>` endpoint first.
Require TLS on the remote resource. Verify name, expiration and chain to a
provisioned trust anchor on each client. Reject unknown or changed keys
without approved renewal, disable plaintext fallback and never send
credentials in a URI. A certificate accepted on first use alone does not
establish identity. Preserve existing authentication. Where user identity
is required, enforce it with CUPS authentication over TLS. A supplied IPP
user field cannot prove ownership. If identity is unavailable, deny private
job access and user-specific actions. A client requiring those operations
remains unsupported until the policy is tested. See
[IPPS](https://www.rfc-editor.org/rfc/rfc7472.html) and
[CUPS certificate management](https://openprinting.github.io/cups/doc/encryption.html).

Discovery is a second opt-in. Prefer CUPS DNS-SD on a compatible Avahi
build. Inspect `Browsing`, `BrowseLocalProtocols`, `DefaultShared`, existing
advertisements, Avahi interface filters, address publication across
families and reflection. Multicast can reach the entire link. A narrow
print ACL cannot narrow the multicast audience. Require the whole discovery
link to be approved. Check UDP 5353 independently of TCP 631.

Verify `_ipps._tcp`, any `_ipp._tcp` entry, SRV host and port, TXT `rp`,
formats, addresses, duplicate announcements and withdrawal. A record must
never imply an insecure fallback. Review instance, host and TXT metadata
for private identifiers. Do not create a second static service or change
global Avahi settings. If publication cannot be scoped, use manual IPPS
only when unintended announcements are demonstrably absent. Otherwise
stop. See [CUPS sharing](https://openprinting.github.io/cups/doc/sharing.html)
and [Avahi controls](https://man.archlinux.org/man/avahi-daemon.conf.5.en).

## ADR 4 | A small local controller with a narrow write boundary

Use Python 3 standard library for validation, state and the CLI. Isolate
the distribution's pycups binding behind a small adapter for typed IPP
operations. Keep the dependency optional for existing installations.
A fixture adapter must run without CUPS. No shell parsing of display output
for authority decisions. Verified locally against CUPS 2.4.21 manuals
and headers and pycups 2.0.4 method signatures, without a server connection.

| Proposed command | Contract |
| --- | --- |
| `inspect`, `status` | Unprivileged read of minimal attributes over a pinned local scheduler socket. Query destinations, classes and selected capabilities. Use a bounded worker and disable interactive prompts. Report inaccessible state as unknown. No job enumeration for display. |
| `plan` | Unprivileged dry-run. Require explicit queue, interface, address, CIDR and discovery choice. Return a deterministic diff, preconditions and blockers. No configuration, service, state file or queue writes. Missing privileged evidence produces an incomplete plan. |
| `apply --dry-run` | Explicitly invoked by an administrator when protected checks are needed. Recompute from trusted local state and show the exact proposed effect and digest without persistent changes. No automatic escalation. |
| `apply` | Separate privileged invocation with the approved intent and digest. Recompute and compare every precondition. Require separate authorization for service activation. Refuse untested profiles. |
| `rollback` | Explicit administrator selects an opaque transaction ID. Preview first. Restore only that transaction's unchanged effects. Retain conflicts for manual review. |

Use `getPrinters`, `getClasses` and `getPrinterAttributes` with minimal
requested attributes where supported. Use `setPrinterOpPolicy` and
`setPrinterShared` only for the selected queue. Never edit scheduler-owned
queue files directly. Do not inherit server overrides or caller-controlled
Python paths, plugins, executable paths or configuration. Use a root-owned
installation, isolated Python, a clean environment, fixed executable paths,
argument arrays, timeouts and bounded output. Treat all responses as data.

Accept one canonical queue token from a conservative ASCII subset with an
alphanumeric first character, then letters, digits, dots, hyphens or
underscores, at most 63 bytes. Require an exact unambiguous match against
inventory. Resolve the interface by kernel index and recheck its name and
address. Parse canonical CIDRs with `ipaddress` in strict mode. Reject
path separators in names, control characters, leading options, unknown
fields, duplicate keys, arbitrary filenames and command fragments.

Return versioned JSON with `schema_version`, `action`, `state`, `changes`,
`blockers` and `requires_privilege`. Stable reason codes distinguish
invalid input, missing evidence, drift, unavailable scheduler, uncertain
transfer and recovery required. Show sensitive intent only in a private
operator preview. Default reports omit identifying values, raw URIs, jobs,
documents, paths, secrets and command stderr. Do not collect telemetry.

## ADR 5 | Guard configuration changes and recovery

Use a tested, version-specific configuration adapter. Detect installed
versions and supported directives each time. [cupsctl](https://openprinting.github.io/cups/doc/man-cupsctl.html)
cannot set explicit listener addresses. Do not assume drop-in or include
support. Preserve unrelated bytes, ACLs, policies and comments. Decline
unsupported syntax, inherited conflicts or ambiguous scope. A validated,
preconfigured listener and ACL can avoid file changes entirely.

1. **Plan.** Snapshot effective listeners, ingress, publication, service
   activation, queues, policies, filters and target state. Include version,
   configuration hashes, ownership, modes, ACLs and security labels in the
   private preconditions. Bind the approval digest to canonical intent,
   the snapshot and adapter version. Never execute a submitted plan.
2. **Prepare.** Require an exclusive maintenance window with no active work,
   no competing writers and an independently verified ingress block during
   changes. Re-read under a local transaction lock. An advisory lock alone
   cannot exclude external editors. If exclusivity or containment cannot
   be guaranteed, stop before mutation. A matching completed state is a no-op.
3. **Stage.** Use trusted directory descriptors, no symlink traversal, regular
   single-link files and exclusive temporary creation. Store preimages,
   original metadata and a phase journal under root-only 0700 storage with
   0600 files. Flush files and directories. Validate a same-filesystem
   candidate with the installed [scheduler syntax test](https://openprinting.github.io/cups/doc/man-cupsd.html)
   (`cupsd -t -c` with the staged file and matching file settings). Check
   semantic scope separately. Never run an untrusted candidate as root.
4. **Apply.** Recheck identity and content immediately before each change.
   Atomically replace only approved files with preserved metadata and
   durable directory sync. Activate restricted policy first under explicit
   service approval, then bind the queue policy and enable sharing last.
   For an already shared queue, keep the new remote path closed until the
   policy is bound. Suppress unintended publication throughout the change.
   Record expected before/after state durably around each step. A file
   rename cannot make queue and daemon operations atomic.
5. **Verify.** Confirm effective sockets, local printing path, denial tests,
   other destinations and publication against the plan before accepting
   service. Exercise the intended network policy only inside the authorized
   test boundary. Keep external ingress closed until these gates pass.
6. **Recover.** On failure or interruption retain containment, compare each
   object with its recorded preimage and intended postimage, and reverse
   only confirmed changes in dependency order. Withdraw publication and
   restore the original share flag and queue policy before removing their
   supporting configuration. Validate restored configuration, obtain service
   approval and recheck listeners, discovery and local queues. An already
   restored state is a no-op. On drift, lost backup, ambiguous outcome or
   failed validation, preserve external edits, stop and report recovery
   required. Keep private evidence for the administrator. Retain backups
   through the rollback window and require explicit cleanup of completed
   transactions. Never delete a queue, firmware, jobs or an unrelated
   backup to recover sharing.
