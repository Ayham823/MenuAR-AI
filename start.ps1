# One local entry point for the Windows CPU workspace.
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $env:PYTHONUTF8 = '1'
    $workspaceUrl = 'http://127.0.0.1:8767/ai/playground/runs'
    $existing = Get-NetTCPConnection -State Listen -LocalPort 8767 -ErrorAction SilentlyContinue
    if ($existing) {
        $page = Invoke-WebRequest -Uri $workspaceUrl -UseBasicParsing -TimeoutSec 8
        if ($page.Content.Contains('id="playground"')) {
            Write-Host "MenuAR AI is already running at $workspaceUrl"
            return
        }
        throw 'Port 8767 belongs to a different service.'
    }
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Install Git for Windows first.' }
    if (Test-Path -LiteralPath $python) {
        & $python -c "import cv2,pycolmap,torch,fastapi,skimage,xatlas,scipy,fast_simplification,segno,uvicorn;from importlib.metadata import version;from backend.level_generation import ENGINE_VERSIONS;assert all(version(k)==v for k,v in ENGINE_VERSIONS.items())"
    }
    if (!(Test-Path -LiteralPath $python) -or $LASTEXITCODE -ne 0) {
        $uv = Get-Command uv -ErrorAction SilentlyContinue
        if (!$uv) {
            if (!(Get-Command py -ErrorAction SilentlyContinue)) { throw 'First setup requires Python 3.12 with py or uv 0.13.0.' }
            py -3.12 -m pip install --user uv==0.13.0
            if ($LASTEXITCODE) { throw 'uv setup failed.' }
            py -3.12 -m uv sync --locked --group engines
        } else {
            & $uv.Source sync --locked --group engines
        }
        if ($LASTEXITCODE) { throw 'Engine setup failed.' }
    }
    foreach ($revision in @('704bace4e6cfa11a778099503dbf5cfa6ece1a7a','8f9c09e13a4e9e2c82e752a80ce763c948cc5626','55888bb7ab24d7a93d59847705842afe14043567','fcefebfe390f688f580b78aef34ea110bdb1d427')) {
        git cat-file -e "$revision^{commit}"
        if ($LASTEXITCODE) {
            git fetch origin $revision
            if ($LASTEXITCODE) { throw 'First setup needs the historical engine commits from GitHub.' }
        }
    }
    Write-Host 'AI Playground   http://127.0.0.1:8767/ai/playground/runs'
    & $python -m scripts.launch_workspace --port 8767 --enable-generation
    if ($LASTEXITCODE) { throw 'Check the workspace startup message above.' }
} finally {
    Pop-Location
}
