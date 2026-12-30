# Start the product on this computer: .\scripts\start_product.ps1
# For a phone on the same private network: .\scripts\start_product.ps1 -PhoneIP 10.0.0.24
# For a phone test that opens straight on the capture, add -DirectCapture. Never for a public server.
param([string]$PhoneIP, [switch]$DirectCapture)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $repo
$python = Join-Path $repo '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $python)) { throw 'Create the locked environment first: uv sync --locked --group engines' }

# Exact versions with checked hashes, installed beside the environment and not into it.
$deps = Join-Path $repo '.local/product/deps'
$env:PYTHONPATH = $deps
& $python -B -c "from importlib.metadata import version as v; import sys; sys.exit(v('websockets') != '15.0.1' or v('python-multipart') != '0.0.22')" 2>$null
if ($LASTEXITCODE) {
    python -m pip --python $python install --target $deps --upgrade --only-binary=:all: --no-deps --require-hashes -r requirements/product-http.txt
    if ($LASTEXITCODE) { throw 'The product server packages could not be installed' }
}

Set-Location (Join-Path $repo 'frontend/product')
if (!(Test-Path -LiteralPath 'node_modules')) {
    npm ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'The interface packages could not be installed' }
}
$env:VITE_SERVICES = 'http'
$env:VITE_API_BASE_URL = '/product/v1'
# Set in both cases, so that a value left in this window cannot add the page to an ordinary build.
$env:VITE_DIRECT_CAPTURE = if ($DirectCapture) { '1' } else { '' }
node --input-type=module -e "import {build} from 'vite'; await build({build:{outDir:'../../.local/product/ui',copyPublicDir:true,emptyOutDir:false}})"
if ($LASTEXITCODE) { throw 'UI build failed' }

Set-Location $repo
& $python -B -m scripts.product_check
if ($LASTEXITCODE) { Write-Warning 'Read the points under "To fix". The server starts anyway.' }
if ($PhoneIP) {
    $ip = [ipaddress]::Parse($PhoneIP)
    if ($ip.AddressFamily -ne 'InterNetwork' -or $ip.ToString() -ne $PhoneIP -or
        $PhoneIP -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)') { throw 'Use a private IPv4 address' }
    $tls = Join-Path $repo '.local/product/tls'
    New-Item -ItemType Directory -Force -Path $tls | Out-Null
    $cert = Join-Path $tls "$PhoneIP.crt"
    $key = Join-Path $tls "$PhoneIP.key"
    $openssl = Join-Path $env:ProgramFiles 'Git/usr/bin/openssl.exe'
    $usable = $false
    if ((Test-Path -LiteralPath $cert) -and (Test-Path -LiteralPath $key)) {
        & $openssl x509 -in $cert -noout -checkend 86400 | Out-Null
        $usable = $LASTEXITCODE -eq 0
        if (!$usable) {
            # Keep the expired pair. The phone asks to accept the new certificate once.
            $old = Get-Date -Format 'yyyyMMddHHmmss'
            Rename-Item -LiteralPath $cert -NewName "$PhoneIP.$old.crt"
            Rename-Item -LiteralPath $key -NewName "$PhoneIP.$old.key"
        }
    }
    if (!$usable) {
        & $openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -days 30 -subj "/CN=$PhoneIP" -addext "subjectAltName=IP:$PhoneIP" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth" -keyout $key -out $cert
        if ($LASTEXITCODE) { throw 'TLS certificate creation failed' }
    }
    & $python -B -m backend.product_server --phone $PhoneIP
} else {
    & $python -B -m backend.product_server
}
