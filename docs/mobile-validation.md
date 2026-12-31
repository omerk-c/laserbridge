# NET-07 | Mobile printing and local management

**Mobile printing is unverified.** The restricted PostScript fixture
proves that an IPPS queue can be discovered and still reject the formats
a mobile client may need. Keep network activation disabled while the
stock MIME and physical acceptance gates are open.

## Inspect a queue locally

Run the controller under the local account that needs the result.
Use an exact queue name and keep it private.

```sh
./laserbridgectl capabilities --queue Unit
```

The command uses the fixed local CUPS Unix socket with the controller's
time limit. It checks that the selected destination is local and that
its identity and configuration revision still match the inventory. It
reports only predefined fields for PDF, PWG Raster, URF, JPEG, raw and
generic input, IPP 2.0 and selected IPP operations. `true` denotes an
advertised value, `false` denotes absence from a populated attribute and
`null` denotes an absent or empty attribute. An invalid response or a
changed destination produces a blocked result.

The result describes the scheduler's advertisement. A destination can
advertise formats and operations that its installed filters, access
policy or TLS endpoint cannot deliver to a client. In particular,
generic input is distinct from the explicit raw media type, and absence
of either from the advertisement does not establish rejection. Use
`Validate-Job` from the intended network to check authorization and
format handling. A successful synthetic submission with verified sink
bytes is a separate gate. Mobile compatibility stays `unverified`.

## Client acceptance

| Client | Conditions and evidence to collect | Current status |
| --- | --- | --- |
| iOS and iPadOS | Use the system print dialog on the trusted test network. Verify one eligible service, the intended IPPS resource, certificate behavior, the negotiated format and physical A4 output. | NOT TESTED |
| Android Default Print Service | Record the Android and print service versions. Verify discovery, format selection, trust, completion and output. | NOT TESTED |
| Android with Mopria Print Service | Record the service version. Check job submission, copies, page range, cancellation and rejection of unsupported options. | NOT TESTED |
| Synthetic IPv4 and IPv6 clients | Check PDF, PWG Raster, URF and JPEG validation against the isolated PostScript profile. Ensure the sink is empty after validation, then verify filtered PostScript output. | PASS for rejection of all four mobile formats |
| Stock CUPS profile | Require explicit raw-format rejection before enabling network listeners. | BLOCKED. Raw validation succeeds on both address families. |

AirPrint uses network discovery. Its appearance in a print dialog alone
does not establish compatibility. The Android Default Print Service and
Mopria Print Service need independent checks. The PWG IPP Everywhere
requirements include IPP 2.0, DNS-SD and PWG Raster. These names describe
test targets. No certification is claimed.
[Apple AirPrint guide](https://support.apple.com/en-us/109349) ·
[Mopria Android guide](https://mopria.org/print-from-android) ·
[PWG IPP Everywhere requirements](https://www.pwg.org/ipp/everywhere.html)

Run the [local scheduler lab](../tests/cups_lab.sh) and the
[IPPS client lab](network-clients.md) before physical tests. On an approved
test network, test untrusted clients and IPv4 and IPv6 separately.
Check DNS-SD withdrawal and access revocation independently. Confirm the
actual document format reaches a validated filter chain and test how the
client handles denied Create-Job, Send-Document and job-status operations.
Use synthetic pages and keep queue identities, job content, printer
identifiers and raw logs private.

## Local administration boundary

The CLI is the supported local status interface for this iteration. Keep
administrative changes in the existing OS/CUPS privilege boundary. The
mobile client uses the restricted print endpoint, with no access to local
management operations. Administration has no standing privilege in the
controller. The isolated staging transaction still requires explicit
administrator invocation. [CUPS security guide](https://openprinting.github.io/cups/doc/security.html)

| Threat | Required control for a future optional interface |
| --- | --- |
| LAN clients reaching management | Local account permissions and a Unix socket for backend communication. Keep management unadvertised and separate from print endpoints. Keep CUPS administrative allowances local. |
| Loopback requests from an untrusted page or DNS rebinding | Prefer a desktop interface. A browser implementation must restrict Host to its configured origin, validate Origin for state changes, disable cross-origin access by default and authenticate the local operator. Loopback alone confers no identity. |
| Cross-site request forgery | Read-only GET endpoints. State changes require authenticated, authorized requests with a session-bound CSRF token and exact Origin validation. Cookies require an explicit SameSite policy. |
| Privilege abuse or shell injection | Keep a fixed, typed action allowlist and reuse validated CUPS or controller operations. Avoid shell endpoints, arbitrary commands, uploaded configuration and privileged web processes. Retain preview, explicit apply and rollback. |
| Job and operator data disclosure | Return fixed, redacted fields. Apply resource bounds and timeouts. Keep job documents, printer and user identities, addresses and credentials out of responses and logs. |

The threat controls above are design requirements for a future web
component. A web interface and its authentication and CSRF controls are
outside this iteration. [OWASP CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)
