param([ValidateSet('setup','verify','product','phone','all','poc02','plan','rebuild','lab')][string]$Mode='setup',[string]$PhoneIP)
$ErrorActionPreference='Stop'
Set-Location (Resolve-Path "$PSScriptRoot/../..")
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONUTF8='1'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='2'
$lab='.local/lab-env/Scripts/python.exe'
$engine='.venv/Scripts/python.exe'
function Assert-Step([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed ($LASTEXITCODE)" }
}
if (!(Get-Command git.exe -ErrorAction SilentlyContinue)) { throw 'Install Git for Windows first.' }
git rev-parse --git-dir
Assert-Step 'Git history required. Use git clone https://github.com/Ayham823/MenuAR-AI.git instead of a ZIP'
if ($Mode -eq 'setup') {
    node.exe -e "const [a,b]=process.versions.node.split('.').map(Number); if(a<22 || (a===22 && b<12)) process.exit(1)"
    Assert-Step 'Node >=22.12'
    foreach ($pin in @('f8c6b05410a1cb3db8f39acfeaa58057601364d3','8f9c09e13a4e9e2c82e752a80ce763c948cc5626','fcefebfe390f688f580b78aef34ea110bdb1d427','3744ef65a17d129770a18d5c6651c13515fe87d7')) {
        git rev-parse --verify --quiet "$pin^{commit}" | Out-Null
        if ($LASTEXITCODE) {
            git fetch --no-tags https://github.com/Ayham823/MenuAR-AI.git $pin
            Assert-Step "Engine revision $pin"
        }
    }
    $uv='uv.exe'
    if (!(Get-Command uv.exe -ErrorAction SilentlyContinue) -or (uv.exe --version) -notmatch '^uv 0\.13\.0\b') {
        $uv='.local/portable-tools/Scripts/uv.exe'
        if (!(Test-Path $uv)) {
            python.exe -m venv .local/portable-tools
            Assert-Step 'Bootstrap Python'
            & .local/portable-tools/Scripts/python.exe -m pip install --only-binary=:all: uv==0.13.0
            Assert-Step 'Install uv'
        }
    }
    & $uv python install 3.12.15 --no-bin --no-registry
    Assert-Step 'CPython'
    & $uv sync --locked --group engines --python 3.12.15
    Assert-Step 'Product environment'
    & $uv pip install --python $engine --target .local/product/deps --no-deps --require-hashes -r requirements/product-http.txt
    Assert-Step 'HTTP dependencies'
    if (!(Test-Path $lab)) {
        & $uv venv .local/lab-env --python 3.12.15
        Assert-Step 'Research runtime'
    }
    & $uv pip install --python $lab --only-binary :all: -r scripts/portable/lab.txt
    Assert-Step 'Lab dependencies'
    npm.cmd --prefix frontend/product ci --no-audit --no-fund
    Assert-Step 'Frontend dependencies'
}
if (!(Test-Path $lab) -or !(Test-Path $engine)) { throw 'Run MenuAR.cmd setup first.' }
$env:PYTHONPATH="$pwd;$pwd/.local/product/deps"
if ($Mode -in 'product','phone') {
    if ($Mode -eq 'phone' -and !$PhoneIP) {
        $PhoneIP=Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
            ForEach-Object { $_.IPv4Address.IPAddress } | Where-Object { $_ -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } | Select-Object -First 1
        if (!$PhoneIP) { throw 'No private network found. Connect to Wi-Fi.' }
    }
    & ./scripts/start_product.ps1 -DirectCapture -Research -PhoneIP $PhoneIP
    Assert-Step 'Product'
    return
}
if ($Mode -in 'setup','verify') {
    & $engine -B -m scripts.product_check
    Assert-Step 'Product readiness'
    $env:VITE_SERVICES='http'
    $env:VITE_DIRECT_CAPTURE='1'
    $env:VITE_API_BASE_URL='/product/v1'
    Push-Location frontend/product
    try {
        npm.cmd run typecheck
        Assert-Step 'TypeScript'
        node.exe --input-type=module -e "import {build} from 'vite'; await build({build:{outDir:'../../.local/product/ui',copyPublicDir:true,emptyOutDir:false}})"
        Assert-Step 'Web build'
    } finally { Pop-Location }
    & $engine -B scripts/portable/smoke.py
    Assert-Step 'Product smoke test'
    $Mode='verify'
}
Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
& $lab -B scripts/portable/run.py $Mode
Assert-Step 'Research'
