# Request and resource telemetry

Times whole responses by route template, counts error codes, samples CPU, memory and disk every five seconds (30 minutes kept) and measures workspace storage at most once a minute. All collections are bounded and process-local. No address, identifier or body is kept. Status 499 means the client left before a response.
