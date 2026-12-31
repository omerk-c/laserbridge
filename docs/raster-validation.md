# NET-A06 | Single-page raster validation

**Lab only. Keep production sharing disabled.** The original
[queue isolation test](queue-isolation.md) checks one fixed PostScript
page. This profile accepts different monochrome pixel data with one
fixed page geometry. It runs two CUPS schedulers under different
unprivileged identities inside one disposable Linux environment.

## Reproduce

Use the [network lab prerequisites](network-clients.md) on Arch x86-64,
Ghostscript, foo2zjs, setpriv and an existing subordinate UID and GID
allocation usable by `unshare --map-auto`. No host account changes or
installation are performed. Run the launcher as an ordinary user.

```sh
bash tools/test.sh
bash tests/net03_lab.sh --raster-queue
```

Exit 0 indicates the lab checks passed. Exit 77 means a required fixture
or ID mapping was unavailable. Exit 2 blocks a run that accepted raw
validation. Other failures, including the 90-second deadline, leave the
result unverified. No physical device or firmware is used.

## Document boundary

- Ghostscript renders the repository A4 test page and a different
  geometric page before submission. Only those synthetic inputs are
  rendered. The network scheduler receives a binary monochrome page
  over IPPS. The output scheduler passes it to foo2zjs.
- The [relay](../tests/net03/raster.py) requires one copy, a filter marker
  and the [minimal binary PBM layout](https://netpbm.sourceforge.net/doc/pbm.html).
  The exact header is `P4\n4960 7016\n`. At 600 dpi the raster contains
  7,016 rows of 620 bytes each. It reads up to one extra byte to detect
  trailing input. It rejects changed dimensions, comments, truncated
  data and multiple pages. The marker alone provides no authentication.
- A fixed destination, title and MIME type replace client options.
  Both CUPS instances set a 4,500,000-byte request limit, a job limit
  of eight and a 30-second job time limit. The backend sets a 15-second
  alarm. The output filter sets a 128 MiB address-space limit and a
  10-second CPU limit. These limits do not establish resistance to
  sustained load or hostile inputs.
- The observer checks both completed jobs, the unshared local queues
  and each ZjStream against a separate direct conversion. Only the 14
  PJL clock digits may differ. This checks routing and output consistency
  with the same converter. Physical scale still requires measurement.

## Authorization and recovery

The [launcher](../tests/net03_lab.sh) maps existing subordinate IDs inside
a private user namespace. The supervisor sets up the private network and
filesystem. Both CUPS processes drop supplementary groups and use
`no_new_privs`. The output socket has mode 0660 in a 0710 directory.
Its group grants the ingress identity access. A third identity must get
a permission error on connect. The ingress identity cannot read the
output configuration. The output identity cannot read the ingress TLS
key or replay directory. The test repeats these checks after restart.

The local socket has a dedicated submission policy for the target.
The lab permits local queue and job queries for its observer. The remote
policy denies job listing and multi-step submission. The ingress identity
must receive HTTP 401 or 403 for the local administration and control
queue paths. Address rules alone returned HTTP 200 on the administration
path in an earlier test. The fixture now requires an explicit authenticated
identity for those locations. See [CUPS operation policies](https://openprinting.github.io/cups/doc/policies.html).

Before local submission the backend exclusively creates an empty marker
for the ingress job ID. An ambiguous response or repeated ID stops the
backend. The test restarts the ingress scheduler and replays a completed
ID directly at the relay. The local job count and output must stay
unchanged. The marker can also suppress a job that never reached the
output scheduler. Reconcile downstream state before retrying. Markers
disappear with the sandbox and provide no protection after host reboot,
job renumbering or resubmission under a new ID.

## Remaining gates

CUPS 2.4.21 exposed PBM through IPP but omitted it from the observed
DNS-SD format list. Automatic client selection remains unverified.
The stock MIME control still accepted raw validation on both IP families.
Keep this profile out of deployment. Verify production service separation,
job metadata privacy on the local socket, durable recovery, real client
formats, the actual driver and physical output independently. Ending
the lab discards the test environment without a host rollback.
