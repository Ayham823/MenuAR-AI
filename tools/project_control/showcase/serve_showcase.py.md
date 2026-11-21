# Unified local showcase server

The server publishes the generated gallery and serves USDZ with the Quick Look
media type. The same origin exposes a separate control snapshot at
`/control/`, behind a locally provisioned HTTP Basic credential. Its directory
is outside the gallery tree. Local Wi-Fi is the intended presentation setting.
Use TLS through an authorized deployment if hosting the site beyond the
development network.
