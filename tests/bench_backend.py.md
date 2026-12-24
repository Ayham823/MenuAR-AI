# Backend timings

Measures level loading, Playground history and session status on authored fixtures:

```powershell
$env:PYTHONPATH = "tests;."; python tests/bench_backend.py result.json
```

Run it on both versions, close together, on the same computer. SQL and file-read counts do not depend
on the load.
