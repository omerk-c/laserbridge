# NET-06 | USB profiles and recovery

The built-in profile table maps a CUPS device URI to a USB vendor and
product, the expected IEEE 1284 model, the firmware path and its startup
wait. The only profile is `1018`. Further models require their own profile
and hardware validation.

| Device URI | Selection |
| --- | --- |
| `laserbridge:/1018` | Uses the single matching USB interface. Discovery continues to advertise this URI. |
| `laserbridge:/1018?port=1-2.3` | Uses the matching interface at the specified Linux USB port. The port in this example is illustrative. |

An administrator can determine the correct bus and port from the USB
device parent in sysfs. Use the parent name, such as `1-2.3`, without the
interface suffix. Do this locally and keep the binding private. A port
binding depends on the host topology and can change after moving a cable,
changing hubs or rebooting. It identifies a location. A compatible
printer on the same port may satisfy the binding on a later invocation.

Keep one queue per physical printer. An unbound queue refuses ambiguous
matches. Explicit bindings isolate queues on different ports. Two
LaserBridge processes targeting the same port share a nonblocking
[flock](https://man7.org/linux/man-pages/man1/flock.1.html) lock in a
root-only runtime directory and serialize descriptor reads, firmware
transfer and print writes. Locks are released when the last owning
process exits. Leave the directories in place during operation.
Other USB backends and direct device access fall outside the lock.

## Firmware and recovery

LaserBridge checks the selected node and sysfs parent before and after
reading the descriptor and before writing. Their identities must stay
stable for the current job. The firmware step uses the fixed profile
path and requires a nonempty regular root-owned file with no symlink
components and no group or other write bit. Use only legally obtained,
verified firmware. The descriptor marker indicates readiness for this
workflow. It cannot authenticate firmware or prove the device's identity.

A missing readiness marker triggers one firmware load and a ten-second
wait for the 1018. The backend then checks the device and requires the
same model and a nonempty firmware version. Unplug, changed identity,
failed transfer or failed verification stops the current job with status
4. The backend does not resend data after an uncertain write. Inspect
the output and reconcile the job before resuming the queue. The
[CUPS backend contract](https://openprinting.github.io/cups/doc/man-backend.html)
defines status 6 as retry later. LaserBridge uses it before writing when
the selected device is absent or its lock is busy.

Device checks and opening the character node are separate operations.
Complete physical hotplug, reconnect and cancellation validation
before deploying changes to a working queue. The
[physical checklist](TESTING.md) covers the pending hardware gates.

## Release evidence

- The 1018 profile has fixture coverage for legacy discovery, explicit
  routing, competing queues, unsafe input, target changes and firmware
  and write failures. The lock tests use the real Linux lock implementation.
- Physical validation of port binding, real firmware re-enumeration,
  cancellation and output is pending.
- The network controller recognizes the legacy URI. Port-bound queue
  staging is outside this profile. Network activation and the release
  candidate remain gated by the stock CUPS MIME finding.
- Arch package release 3 keeps source version 1.0.0 and adds util-linux
  for `flock`. The package contains the backend and MIT license.
