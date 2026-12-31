# Validation checklist

Run offline tests first. The following commands use synthetic inputs and
discard rendered output. They send no jobs.

```sh
python3 -B -m unittest discover -s tests -v
gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=nullpage tests/a4-test.ps tests/multipage-test.ps
```

The original 1.0.0 build passed 13 backend tests and a nullpage render.
See the [package lab](package-validation.md) for the separate A12 checks.
A rendered page or a successful USB write cannot establish physical success.

## Manual gates

**A09–A11 remain NOT TESTED.** Obtain separate approval for each physical
test session, power action or system change. Do not replace a working
backend for validation. Verify the installed build and its owner first.
Results from a different installed version apply only to that version.
Use one printer, one known local queue and an empty job list. Stop on
ambiguous identity, unexpected jobs, partial output or a configuration
change. Reconcile output before any retry.

### A09 — Local A4 and sequence

1. Confirm the expected printer, approved firmware provenance, A4 paper,
   local USB route and matching filter and PPD. Keep identifying values
   private. Record a baseline without altering defaults.
2. With approval, submit one copy of [the A4 reference](../tests/a4-test.ps)
   through the selected local queue at actual size. Check the frame,
   fine lines, grayscale, bottom edge and text. Measure the marked 100 mm
   edge with a ruler and record the actual measurement.
3. After confirming the first result, use [the three-page sequence](../tests/multipage-test.ps)
   for an approved multi-page run. To exercise PDF conversion, first create a
   disposable local PDF in a private directory using Ghostscript's pdfwrite
   device. Verify exactly three A4 pages before submitting. Check labels
   1, 2 and 3, matching bar counts, tick spacing, legibility and no missing
   or duplicate sheets. Remove temporary files after the test.

### A10 — Windows and Linux clients

Keep this gate blocked until the network policy and format restrictions
have been validated for the real filter chain. Use an isolated trusted
network with verified IPPS certificates and an explicitly selected queue.
Test Windows and Linux independently. Record client version, selected
format, discovery or manual setup, physical output and cleanup for each.
Stop if trust checks fail or a client requires a blocked operation.

### A11 — Power and recovery

Schedule each interruption separately. With no pending jobs, check
three printer power cycles, a USB disconnect and reconnect, and a host
reboot. Verify the same target, preserved local settings and firmware
readiness after each event. For a port-bound queue, confirm the binding
after reconnect and reboot. See the [USB profiles guide](usb-profiles.md).
An approved follow-up print should complete
once. Do not disconnect during a production job or replay uncertain output.

## Sanitized evidence

| Gate | Build and environment | Expected | Observed | Decision |
| --- | --- | --- | --- | --- |
| A09 | Installed version, OS, media | One reference, 100 mm edge, three sequential pages | Pending | NOT TESTED |
| A10 | Client OS and format per run | Verified IPPS and correct output | Pending network gates | BLOCKED |
| A11 | Installed version and interruption type | Local queue preserved, no replay | Pending | NOT TESTED |

Store only sanitized results. Omit serials, addresses, queue and job names,
user identifiers, system paths, raw logs, documents and firmware.
