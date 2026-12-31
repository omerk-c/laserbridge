# NET-A06 | Isolating a network queue from stock CUPS

**Keep direct sharing disabled.** In the stock CUPS 2.4.21 lab,
`Validate-Job` accepted `application/vnd.cups-raw` on IPv4 and IPv6.
A missing advertisement cannot prove rejection. The
[controller](controller.md) now returns a blocker and an empty list of
proposed changes for network plans. The socket-only staging transaction
retains its previous behavior.

The [raster profile](raster-validation.md) separately tests variable
pixel data, two service identities and duplicate handoff prevention.

## Reproduce the experiment

Use the unprivileged [network lab](network-clients.md) prerequisites on
Arch x86-64, plus locally reviewed Ghostscript and foo2zjs executables.
Run the offline tests first. Run each profile independently and capture
its exit code. No hardware, host queues or firmware are needed.

```sh
bash tools/test.sh
bash tests/net03_lab.sh --stock-mime
bash tests/net03_lab.sh --require-raw-rejection
bash tests/net03_lab.sh --isolated-queue
```

| Profile | Observed result | Interpretation |
| --- | --- | --- |
| Stock control | 2, BLOCKED | Direct exposure fails the raw validation gate on both families. |
| Restricted control | 0, PASS | A dedicated PostScript MIME database rejects raw validation. The sink receives a marked synthetic page. |
| Isolated queue | 0, PASS | A dedicated network scheduler rejects raw validation. A separate local scheduler converts two approved pages with its stock MIME database intact. |

Exit 77 means missing prerequisites. A timeout or an unexpected exit
leaves the result unverified. Raw probes use only Validate-Job. Never send
a raw print job to verify this policy.

## Where the bytes go

1. The IPPS client targets the only queue in the network scheduler. Its
   private [DataDir](https://openprinting.github.io/cups/doc/man-cups-files.conf.html)
   limits the MIME database for that instance. The distribution files and
   the local scheduler's conversion rules stay untouched.
2. A fixture filter marks the synthetic page. The [test backend](../tests/net03/relay.py)
   accepts one copy of exactly that marked page on standard input.
   It strips the marker and uses pycups over a fixed Unix socket to submit
   PostScript to one fixed destination. It discards the client title and
   options. A missing marker, additional copy, truncated input or trailing
   byte must stop the relay before a downstream job is created.
3. The [local scheduler](../tests/net03/isolated.sh) listens only on that
   socket. Both local queues remain unshared. Ghostscript rasterizes the
   page at 600 dpi and foo2zjs produces a monochrome A4 ZjStream in a
   temporary sink. A direct conversion through the same filter supplies
   the reference. The comparison permits only the 14 clock digits in one
   PJL JobAttr4 field to vary. Length, framing and all other bytes must
   match for each page.
4. The observer verifies completion on both schedulers, checks the target
   of each local job and compares local queue attributes, configuration
   and PPDs with their baseline after each job and after withdrawal.
   The second local queue has no network counterpart. A request for that
   destination through the IPPS resource must return the IPP error
   `client-error-not-found` even when HTTP transport succeeds.

## Deployment boundary

The relay is a test fixture. Its exact page comparison would reject
ordinary documents. Do not install it or treat its marker as an
authentication mechanism. Both schedulers share a disposable sandbox
and a test identity. This demonstrates routing and conversion only.
A submitted local job can still fail after the upstream handoff.
The observer checks downstream completion separately.

Before deployment, require independent service identities and restricted
socket permissions, bounded conversion for untrusted content, handling
of automatic format detection and multi-step operations, job ownership,
cancellation and recovery without duplicate output. Verify the actual
printer driver, physical scale, reconnection and client compatibility.
Do not expose an existing queue or edit a shared MIME database to bypass
these checks. The lab disappears on exit. Reverting the source changes
requires no host configuration rollback.
