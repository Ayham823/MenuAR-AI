# Browser fixture reliability

During Windows restoration, the original 15-second Stage 07 and 60-second Stage 09 origin waits timed out in some runs. All 15 eventually passed with explicit locked Python selection and by running Stage 09 on its own after the Python suite. The legacy failures were before browser initialization. The historical record does not isolate slow Python import, fixture construction, host I/O contention, or interpreter selection as the root cause.

The shared runner starts one Python process per suite. It captures interpreter selection and actual Python version, spawn, Python entry, fixture build start/end, app construction, origin, readiness probes, Chromium version/launch, graceful EOF shutdown, and temporary store release. Python reports process CPU time and native peak RSS. Node reports runner RSS at each phase. These are process-level observations. Chromium child-process aggregate memory and disk saturation are unmeasured.

| Phase | Bound |
| --- | --- |
| Spawn through announced origin | 45 seconds for Stage 07 and 120 seconds for the larger Stage 09 fixture |
| Announced origin through successful readiness | 10 seconds total, with bounded loopback GETs |
| Chromium launch | 30 seconds |
| Shutdown | 10 seconds browser close, 5 seconds graceful fixture exit, then at most 5 seconds after forced termination |

Each suite gets one fixture startup attempt. A timeout or forced termination fails the run. Setup failure attempts cleanup, and cleanup failures remain visible alongside setup errors. Health polling has a single deadline and does not retry test assertions. Browser scenario assertions, screenshots, and timeouts inside the test cases are unchanged.

The first instrumented Windows run used explicit locked CPython 3.12.14, Node 22.17.1 and Chromium 159.0.8154.6. All 15 checks passed in 32.3 seconds. Stage 07 announced its origin at 3.33 seconds, became ready at 3.53 seconds, and launched Chromium at 5.32 seconds. Stage 09 announced its origin at 7.55 seconds, became ready at 7.71 seconds, and launched Chromium at 7.89 seconds. Stage 09 built its fixture in 6.39 seconds, and the Python process peaked at 99.4 MB across the run. Graceful cleanup took 0.28 seconds for Stage 07 and 0.41 seconds for Stage 09. See the [verification record](VERIFICATION.md) for further measurements and exact-head CI disposition. Repeat ordinary cold runs on a second physical host before closing the reliability item.
