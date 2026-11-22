# Phone upload gateway

The Windows gateway pairs one browser using a one-time link, then forwards
requests to a separate loopback-only MenuAR preview. It restricts the Host
and write Origin, bounds upload transport, clears the pairing URL after
use, and expires after two hours. It forwards only the preview session
cookie. Use it on trusted Wi-Fi with an isolated preview data directory.
The LAN connection uses HTTP. Keep the pairing file out of Git and stop the
isolated preview when finished.
