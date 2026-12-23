# Response protections

Adds browser protection headers without replacing a page's own policy, refuses addresses over 8 KiB, and refuses non-loopback Host names when a local workspace origin is configured (DNS rebinding). Existing grant, origin and context checks still apply.
