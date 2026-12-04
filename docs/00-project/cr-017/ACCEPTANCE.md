# Cross-device acceptance evidence

**Status: pending physical acceptance.** The restored Windows host is the one available physical computer for these runs. The local regression creates two independently initialized stores and exercises both exchange directions, lineage verification, replays, denial, conflict and restoration to an empty path. It cannot establish cross-device acceptance.

Run the [two-host command guide and synthetic fixture generator](TWO-HOST-DRILL.md) after both devices are authorized. The owner or responsible operator records evidence from at least two distinct authorized physical computers. This is a minimum verification requirement. Use synthetic material only and record device labels rather than serials, names or credentials.

| Required evidence | Host A | Host B |
| --- | --- | --- |
| Independent checkout and exact accepted CR-017 revision | Local then remote PR head must be recorded | Pending |
| Lock hashes, installed versions and full Python/browser suites | Local restoration and CR-017 runs are recorded in [verification](VERIFICATION.md) | Pending |
| Independent local SQLite root, scratch, credentials and scope | Locally simulated, plus restored development baseline | Pending |
| A to B and B to A exchange | Same-host regression evidence only | Pending |
| Pin and lineage verification | Same-host regression evidence only | Pending |
| Wrong credentials, wrong scope, modified packet and conflict denials | Same-host regression evidence only | Pending |
| Byte/digest replay and an independent empty-path restore | Same-host regression evidence only | Pending |
| Complete repeat on both machines with independent reviewer | Pending physical run | Pending |

For each direction record exact head and both lock digests, sender and destination scope aliases, packet and individual digests/sizes, original and mapped IDs, role and lineage pins, approval disposition, test outcomes, and distinct root evidence. Separately verify the rejected case and confirm that it failed before becoming visible as committed data. Repeat the import into a freshly initialized root with newly provisioned local credentials. Sign the result after checking both hosts. Keep package bodies and credentials out of PR evidence.
