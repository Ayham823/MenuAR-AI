# Stage 09 browser checks

Runs six browser scenarios against the Stage 09 loopback fixture. They exercise Research and Control evidence, malformed or stale projections, desktop and mobile rendering, scoped thumbnail digests and fallback, local PNG validation, and authorization changes during pending analysis. The shared npm command runs these alongside the Stage 07 and spatial-study checks. Screenshots use the configured local evidence directory.

The JPEG test waits for one capture POST for the initial pair and two for
the third photo. Each worker has a 20 second server deadline. The test gives
each response up to 25 seconds including transport, asserts HTTP 200 for
every comparison, then applies the normal 8 second UI deadline. Duplicate
pixels are rejected in the browser without another worker call.
