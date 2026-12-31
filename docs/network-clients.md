# NET-03 | IPPS clients and DNS-SD verification

**Network release is blocked.** With the stock CUPS 2.4.21 MIME database,
Validate-Job accepted `application/vnd.cups-raw` over both IPv4 and IPv6.
The test sent only a validation request for that format. The
[controller](controller.md) keeps live network activation disabled.
The [security review](security-review.md) covers the restricted lab profile,
the USB regression fix and remaining limitations.

## Run the isolated clients

Use an ordinary account on an Arch x86-64 test system. The lab needs
unprivileged nested user and network namespaces, virtual Ethernet support,
IPv6, Bubblewrap, util-linux, iproute2, libarchive, coreutils, D-Bus, Avahi,
OpenSSL, Python, pycups, dnspython and PAM with pam_unix. Use the distribution's CUPS tools
and matching cached `cups` package (epoch 2, version 2.4.21-1).
The launcher extracts the scheduler into a temporary filesystem.

From the source root, run the offline suite first. Compare both strict
runs. The first uses a dedicated PostScript database. The second uses the
distribution database and currently exits 2. Keep the host settings intact.

```sh
python3 -B -m unittest discover -s tests -v
bash tests/net03_lab.sh --require-raw-rejection
bash tests/net03_lab.sh --stock-mime
```

For an additional [two-scheduler test](queue-isolation.md), run
`bash tests/net03_lab.sh --isolated-queue` with Ghostscript and foo2zjs.
It compares the filtered device stream and verifies that the stock local
queues remain unshared. Only the dedicated test scheduler accepts IPPS.

The [single-page raster lab](raster-validation.md) uses
`bash tests/net03_lab.sh --raster-queue` with subordinate UID and GID
mappings. It checks two different documents and a scheduler restart.

The [launcher](../tests/net03_lab.sh) creates a fresh private network
and filesystem. The server and two client networks have no upstream route.
The client mounts the public test certificates and a private copy of its
configuration. The short-lived keys, queue state, synthetic documents and
logs disappear with the sandbox. Run only the launcher. The internal
scripts depend on these mounts and network boundaries.

| Result | Interpretation |
| --- | --- |
| 0 with `--require-raw-rejection` | The lab assertions passed and the raw validation request was rejected on both address families. Additional release gates still apply. |
| 2 with `BLOCKED network release` | At least one client received success for raw validation. Keep remote printing disabled. |
| 77 | The pinned package fixture was unavailable. Record a skipped lab. |
| 124 or another unexpected failure | Check the 90-second deadline, namespace support, dependencies and last reported test stage. |

For diagnosis, `bash tests/net03_lab.sh` reports the raw result but permits
exit 0 when the remaining assertions pass. Read the `BLOCKED` line before
interpreting the run. The harness tests an isolated scheduler directly.
The NET-02 staging transaction has its own [socket-only lab](../tests/cups_lab.sh).

## Client setup in a disposable environment

The launcher performs the following steps automatically. The example
addresses and certificates exist only inside the lab.

1. Provision the client with the trusted test CA and matching public
   server certificate over a separate trusted channel. Verify the hostname,
   validity period and issuer. The CUPS client requests encryption, requires
   certificate validation and disables trust on first use and arbitrary
   roots. Review the [CUPS certificate settings](https://openprinting.github.io/cups/doc/encryption.html).
2. Use the manual endpoint `ipps://printlab.local:8631/printers/Unit`.
   The fixture supplies both addresses in the client hosts file. This
   makes direct IPPS usable independently of multicast discovery. A
   deployment must use the approved host, port and queue from its own
   administrator. Keep credentials out of the URI.
3. For discovery, resolve `_ipps._tcp.local.` on the approved link. Check
   the SRV target and port, TXT `rp=printers/Unit` and `pdl` against the
   selected queue. CUPS also published `_ipp._tcp` for the same target,
   port and resource in this run. Use the verified IPPS endpoint. A
   service announcement cannot establish trust or certification.
4. On Linux the [client](../tests/net03/client.py) runs
   [ipptool](https://openprinting.github.io/cups/doc/man-ipptool.html)
   separately with `-4` and `-6`. The [IPP checks](../tests/net03/print.test)
   query capabilities, validate the format, submit a single synthetic
   PostScript page and check its assigned ID. A local observer waits for
   completion over the private CUPS socket. The server compares the bytes
   with the expected output from its test filter.
   This exercises a synthetic backend. Physical output and the 1018
   rendering chain require separate tests.
5. For a future Windows lab, provision the approved trust chain in the
   test client certificate store. Confirm the client supports an IPP URL
   and a mutually supported format before adding a temporary printer.
   Use the approved secure endpoint with the platform's IPP setup flow.
   Stop if certificate validation fails or the client requires plaintext.
   Record the OS build, selected format, job result and cleanup separately.
   Windows interoperability remains untested. See
   [Microsoft PrintManagement](https://learn.microsoft.com/en-us/powershell/module/printmanagement/add-printer?view=windowsserver2025-ps).
6. The lab restores the local-only operation policy before unsharing
   the queue. Its observer checks for a multicast goodbye with TTL zero and performs fresh IPP and IPPS
   lookups. A separate client test should also verify cache expiry after
   a server restart. Discard test queues and test trust anchors with the
   disposable clients.

## Renewal and optional authentication

After withdrawal the launcher stops only the isolated scheduler. It issues
a new key and certificate under the same test CA, then restarts the
scheduler. The Python client validates the chain and address and compares
the full leaf against a provisioned copy. It rejects the previous match
after renewal and accepts the new approved copy on IPv4 and IPv6. This
pin check is specific to the test client. Production clients require a
separately trusted way to distribute approved replacements.

A second CUPS policy restricts validation to one temporary account over
IPPS. The excluded network still receives a denial. On the trusted
network, CUPS challenges an anonymous request and accepts authenticated
Validate-Job. An authenticated Get-Jobs remains forbidden. The lab
revokes the policy and checks that these probes produced no extra
output. The disposable PAM data and random credential disappear with
the namespace. The test checks the scheduler warning log for the
credential and its Basic encoding without emitting the log.

## Observed limits

| Gate | Evidence in this lab | Remaining work |
| --- | --- | --- |
| A05 | IPPS submission succeeded on both families. The excluded client received HTTP 403 on Validate-Job. The trusted client received 403 on the administration and control queue paths. | See NET-04 for operation and target URI checks. Test job ownership, firewall scope and address changes separately. |
| A06 | Five client checks per family passed with a separate local completion check. Unsupported MIME validation and submission were rejected. The test sink received the exact filtered bytes. [Raw validation](../tests/net03/raw.test) was rejected only in the restricted profile. | Require raw rejection before release. Verify PDF, raster, copies, privacy and real conversion separately. |
| A07 | IPv4 multicast was silent before sharing and on the excluded link. The trusted client resolved a single IPPS instance and observed withdrawal. | IPv6 multicast, OS discovery UI, restart and cache behavior remain untested. |
| A14 | The lab trusted its issued certificate. Python TLS checks rejected an unknown issuer and a wrong hostname. The IPv4 listener refused plaintext. OpenSSL rejected the expired leaf at a simulated verification time. | NET-08 verified replacement with the Python lab client. Check renewal on each real client and test recovery with the deployed trust store. |

Keep the test policy confined to this fixture. It targets a single synthetic
destination, uses a private D-Bus instance and denies remote job queries.
The [acceptance matrix](network-validation.md)
describes the broader security, packaging and hardware checks.
