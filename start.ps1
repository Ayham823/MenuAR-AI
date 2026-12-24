# One local entry point for Windows and the isolated Docker workspace.
[CmdletBinding(DefaultParameterSetName = 'Native')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Docker')]
    [switch]$Docker,
    [Parameter(ParameterSetName = 'Docker')]
    [switch]$Prepare,
    [Parameter(Mandatory, ParameterSetName = 'Status')]
    [switch]$Status,
    [Parameter(Mandatory, ParameterSetName = 'Doctor')]
    [switch]$Doctor,
    [Parameter(Mandatory, ParameterSetName = 'Sync')]
    [switch]$Sync,
    [switch]$Offline
)
if ($Prepare -and $Offline) { throw 'Choose either -Prepare or -Offline.' }
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $env:PYTHONUTF8 = '1'
    if ($Status -or $Doctor -or $Sync) {
        $python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
        if (-not (Test-Path -LiteralPath $python)) { throw 'Run start.ps1 once online to prepare this computer.' }
        $options = @($PSCmdlet.ParameterSetName.ToLowerInvariant())
        if ($Offline) { $options += '--offline' }
        & $python -m scripts.workspace @options
        exit $LASTEXITCODE
    }
    if ($Docker) {
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            throw 'Install Docker Desktop and start the Linux engine.'
        }
        docker compose version --short
        if ($LASTEXITCODE -ne 0) { throw 'Docker Compose v2 is required.' }

        $bridge = Join-Path $PSScriptRoot 'scripts/container_bridge.py'
        $python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
        $mode = if ($Prepare) { '--start' } else { '--offline' }
        if (Test-Path -LiteralPath $python) {
            & $python $bridge $mode
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            py -3.12 $bridge $mode
        } else {
            throw 'Install Python 3.12 for the local Docker bridge.'
        }
        if ($LASTEXITCODE -ne 0) { throw 'Docker workspace startup failed. See the message above.' }
        return
    }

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
        if ($Offline) { throw 'Run start.ps1 once online to prepare the locked native dependencies.' }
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
    # Every engine version names its own commit, so a new version needs no change here.
    $revisions = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'configs\engines') -Filter *.json |
        ForEach-Object { (Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json).commit } |
        Sort-Object -Unique
    foreach ($revision in $revisions) {
        git cat-file -e "$revision^{commit}"
        if ($LASTEXITCODE) {
            if ($Offline) { throw "Missing local engine revision $revision. Prepare online once." }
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
