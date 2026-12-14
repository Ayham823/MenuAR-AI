# Local workspace launcher

The launcher preserves independently generated Research and Control identities in a dedicated root.
Reader secrets stay in memory and the corresponding grants are revoked on orderly shutdown. The
server only binds to IPv4 loopback and uses the existing origin and workspace checks. Unknown
existing stores are rejected before migrations or provisioning.
