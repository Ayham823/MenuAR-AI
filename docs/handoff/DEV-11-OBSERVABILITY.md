# DEV-11 — observability, performance and local security

## الخلاصة بالعربية

- لوحة واحدة، **Project Control** في قسم System، تعرض صحة الخدمات والمحركات، والأداء، والأخطاء وأسبابها، والسجلات، والأمان.
- الأمر `python -m backend.diagnose` يفحص الجهاز ويشرح الأخطاء، حتى إن لم تعمل المنصة.
- سجل موحد في `logs/menuar.jsonl` داخل مجلد بيانات المنصة، بلا رموز دخول ولا محتوى طلبات.
- لم يتغير Docker أو CI/CD أو `start.ps1` أو المزامنة أو النسخ الاحتياطي أو التراخيص أو خوارزميات الذكاء الاصطناعي.

## Scope

Requested by the owner on 2026-12-23 as queue item Q15. Starting commit `704bace` (main after #246). Codex works in #247 and #248, so this change adds new modules and touches shared files only where they are connected. Docker, CI, `start.ps1`, synchronization, backup, licensing and AI development are excluded.

## Plan and state

| Part | Work | State |
| --- | --- | --- |
| Observability | Checks for the database, artifact store, access grants, log, reconstruction runner, phone sharing, disk and memory. Runtime checks for E01–E08 against `pyproject.toml` pins | Done |
| Logging | One JSON-lines format, size-limited rotation, redaction, request IDs | Done for the server and generation runs. Command-line tools keep their own output |
| Performance | Response times by route, CPU, memory and disk every 5 s, storage by area, engine CPU time and peak memory per run | Done for `colmap-sparse-v1` runs |
| Error handling | Cause and next step for each code, engine log recognition, search by request ID | Done |
| Security | Host name check against DNS rebinding, browser headers on all responses, 8 KiB address limit, no server banner, 64-connection limit | Done |
| Project Control | One page with refresh, pause, light and dark themes, phone layout and keyboard-readable charts | Done |
| After #248 merged | Measure Playground runs with `backend.measured_run` | Done. New trials record CPU time and peak memory; old trials are unchanged |
| Later | History across restarts, notifications, measurement of killed runs and of Blender child processes | Not started |

## Results on the owner's Windows computer, 2026-12-23

Windows 11, Python 3.12, locked `engines` group, 12 logical CPUs, 15.7 GiB RAM.

| Check | Before | After |
| --- | --- | --- |
| Python tests | 422 passed | 451 passed (29 new) |
| Browser tests, including accessibility checks | Not run | 31 passed (2 new) |
| Median `/health/live` response, three runs of 1,000 requests | 2.0–2.2 ms | 3.3–3.9 ms |

The added 1.3–1.6 ms per request pays for the log entry, timing and header checks.

One complete run through the launcher used six **synthetic** photos and a disposable store. COLMAP placed 6 of 6 photos in 41.2 s, with 70.7 s of CPU time and 516 MiB peak memory. The point cloud was byte-identical to a direct engine run (`e6f68ec3…`), so measuring did not change the output. The dashboard snapshot took 12.8 ms (median), and 203 ms the first time. These numbers describe one computer and are not evidence about food reconstruction.

### Fault found and fixed

The first complete run stalled: the engine process never started working. On Windows it inherited the launcher's standard input, which the launcher was already reading under its hidden `--stdio-shutdown` option. The generation runner now gives the engine no standard input. A normal start without that option should not be affected; this was not tested.

## Limits

- "Ready" for an engine means its packages match the pins. It does not measure quality.
- Request totals, charts and errors restart with the server. The log file stays.
- The dashboard needs a working database for its access check. Use the command when it does not open.
- Linux readings are implemented but were not run on Linux here. CI covers them on the pull request.
- Checks ran on this computer only. Independent review and owner approval are still required.
