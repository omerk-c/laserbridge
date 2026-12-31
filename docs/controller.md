# NET-02 | Inspect and stage one CUPS queue

`laserbridgectl` is an experimental Linux controller. It is separate from
the v1.0.0 USB backend and its package. **Network activation is disabled.**
The only write profile is a disposable, Unix-socket-only CUPS lab.
Never replace a working scheduler configuration to satisfy this profile.

## Inspect and plan

Use Python 3.11+ with the distribution's pycups binding and iproute2.
The executable pins the local CUPS socket and suppresses password prompts.
These examples use synthetic values. Running the read commands contacts
the local scheduler and may trigger socket activation.

```sh
./laserbridgectl inspect
./laserbridgectl status --queue Unit
./laserbridgectl capabilities --queue Unit
./laserbridgectl plan --queue Unit --interface net0 \
  --address 192.168.50.2 --subnet 192.168.50.0/24 --discovery off
```

`inspect` reports counts. Supply an exact queue name to inspect that
destination. `status` requires a queue. A successful query establishes
scheduler reachability only. It cannot establish physical printer readiness.
`capabilities` reports predefined IPP attributes advertised by an exact
local queue. See the [mobile validation guide](mobile-validation.md) for
the scope and interpretation of the output.

`plan` has no write path. Choose one interface, one assigned host address,
one canonical on-link prefix and an explicit discovery choice (on or off).
This initial profile accepts private IPv4 or IPv6 unique-local ranges.
It requires the host address inside the selected prefix. It grants no
access to the other family. A missing interface, raw or ambiguous queue,
class membership, additional shared queue, conflicting backend or unknown
attributes prevent approval. A model string is only a screening check.
The plan cannot establish driver integrity, TLS trust, ingress controls,
publication scope or USB device identity.

Commands emit one JSON object. Schema 1 includes `action`, `state`,
`changes`, `blockers` and `requires_privilege`. Exit 0 indicates a successful
operation or a verified no-op. Exit 2 means blocked. Help is plain text.
Queue names, URIs, network addresses and raw exceptions are omitted.
Keep inputs and transaction identifiers private.

Network plans leave `changes` empty. For local LaserBridge queues the
controller checks the selected queue's format advertisement again against
the same identity and configuration revision. A raw MIME type, including
case variants and parameters, yields `raw_format_advertised`. A missing
or negative advertisement leaves `raw_rejection_unverified`. Neither
result permits direct sharing. See the [isolated queue experiment](queue-isolation.md).

`--stage-only` with discovery off substitutes a privileged preflight for
the future network checks. It cannot enable a listener or publish a service.

## Scope of the lab transaction

The privileged CLI requires an independently authorized administrator.
It never elevates privileges. Use only a trusted installation in an exclusive
maintenance window. Stop other writers, ensure no jobs are pending and keep
the lab disconnected. The lock only coordinates instances of this tool.
CUPS offers no conditional update for this flag. An administrator outside
the lock can race the last check. Do not proceed without exclusive control.

The staging adapter expects CUPS 2.4.21, the exact lab profile in
[the disposable test](../tests/cups_lab.sh), a single Unix listener and a
pre-existing administrator-owned `/var/lib/laserbridge` directory with
mode 0700. It rejects symlinks, unsafe ownership, group/world-writable
ancestors, unexpected sockets, active jobs and unknown configurations.
It does not edit scheduler files, defaults, policies, PPDs, firmware,
firewall rules or Avahi settings. It does not restart services.

| Operation | Required inputs and effect |
| --- | --- |
| Preview | `apply` with the same explicit plan inputs, `--stage-only --dry-run` and discovery off. This returns a transaction digest without saving a journal. |
| Stage | Repeat the inputs with `--maintenance --transaction ID` in place of `--dry-run`. This attests exclusive control and approves that exact preview. Only the selected queue's `printer-is-shared` flag can change from false to true. |
| Preview restoration | `rollback --transaction ID --dry-run` checks the recorded postcondition. |
| Restore | `rollback --transaction ID --maintenance` returns the owned flag to false. Confirm the result before changing any listener or discovery setting. |

The staged flag persists in CUPS. **Restore it before connecting the lab to
any network or changing its configuration.** A later change to listeners or
discovery could expose a staged queue. Production use remains blocked by
the [NET-01 findings](net-01-audit.md), especially A08.

## Recovery

One slot holds the latest transaction. The only eligible original value is
false. The private mode 0600 journal records the queue, transaction ID,
phase and state fingerprints. Temporary creation is exclusive. Replacement
uses a same-directory rename and file and directory sync. The flag itself
is changed through CUPS. These operations cannot be atomic together.

- Repeating a completed operation with the same inputs and unchanged
  state is a no-op. A new stage after restoration needs a new preview.
- If state changed, an external edit, a scheduler restart or a stale
  identifier may invalidate the snapshot. Do not overwrite the new state.
- On timeout, missing or invalid journal, or an interrupted `applying` or
  `restoring` phase, keep the lab isolated. Preserve the journal. Compare
  the current queue identity, share flag, listeners and policies against
  the approved maintenance baseline. Never infer the outcome of a lost IPP
  response. Reconcile with the administrator or discard the entire disposable
  lab. Do not delete a journal to retry a live change.

## Reproduce the checks

```sh
python3 -B -m unittest discover -s tests -v
bash tests/cups_lab.sh
```

The optional lab requires an unprivileged Arch x86-64 environment with
Bubblewrap, bsdtar, Python, pycups and the matching cached CUPS package
specified in the script. Exit 77 indicates an unavailable package fixture.
The script starts a temporary scheduler in separate namespaces, masks USB
and firmware, checks the configuration and uses two synthetic queues.
A placeholder PPD identifies the test queue. The control queue is raw.
CUPS may warn about legacy queues and drivers. No job is submitted.

The lab invokes the transaction function as the sandbox owner and substitutes
a synthetic link identity. It verifies the real CUPS flag, repeated apply and
rollback, control queue preservation, conflicting edits and interruption.
The privileged CLI path, actual LAN, filtering, IPPS, discovery and hardware
require separate validation. See the [acceptance plan](network-validation.md).
