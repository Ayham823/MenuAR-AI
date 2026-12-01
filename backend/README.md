# Stage 05 backend

The application factory is `backend.app:create_app`. Install the locked environment first. Run this baseline on loopback with synthetic data. Configure a dedicated data root outside tracked files. The default is the ignored `.local/stage05` directory.

```powershell
$env:MENUAR_DATA_DIR = Join-Path $PWD '.local/stage05'
uv run --locked python -m backend.admin init
$identity = [guid]::NewGuid().ToString('N')
$scope = [guid]::NewGuid().ToString('N')
$env:MENUAR_ACCESS_TOKEN = uv run --locked python -c "from secrets import token_urlsafe; print(token_urlsafe(32))"
uv run --locked python -m backend.admin grant $identity $scope research development operator
$token = $env:MENUAR_ACCESS_TOKEN
Remove-Item Env:MENUAR_ACCESS_TOKEN
uv run --locked uvicorn backend.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

With the server running, use the generated scope and bearer credential in the client session. Keep the token out of Git and logs. Pass an `Idempotency-Key` for each distinct mutation. The local operator command also exposes `recover` for artifact reconciliation. The database schema and migration procedures, API, and access limitations are documented together. [Database](../docs/02-architecture/stage-05/DATABASE.md) · [API](../docs/02-architecture/stage-05/API.md) · [Storage and access](../docs/02-architecture/stage-05/STORAGE-AND-ACCESS.md)
