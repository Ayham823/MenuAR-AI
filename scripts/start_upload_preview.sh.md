# Start the local upload preview

Run this script in the existing MenuAR Ubuntu installation. It uses the
backend Python environment for HTTP and the research Python environment for
TripoSR and USDZ export. It builds a temporary gallery with an upload link,
then runs the worker and one API on loopback. Local job data and accounts
remain under the configured data directory. Opening the upload form creates
a local browser session automatically. The launcher binds to IPv4 loopback
and disables forwarded proxy headers. Use a dedicated preview data directory.

The optional `MENUAR_ROOT`, `MENUAR_DEMO_DIR` and `MENUAR_UPLOAD_PORT`
variables override the installed runtimes, data location and local port.
Set `MENUAR_PUBLIC_ORIGIN` when an authenticated LAN gateway supplies
the externally reachable address for menu and gallery QR codes.
Stop the preview with Ctrl+C. Serve the published customer app at a
reachable origin for separate physical-phone testing.
