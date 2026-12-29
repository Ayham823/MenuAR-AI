param([string]$PhoneIP)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../frontend/product')
$env:VITE_SERVICES = 'http'
$env:VITE_API_BASE_URL = '/product/v1'
node --input-type=module -e "import {build} from 'vite'; await build({build:{outDir:'../../.local/product/ui',copyPublicDir:true,emptyOutDir:false}})"
if ($LASTEXITCODE) { throw 'UI build failed' }
Set-Location (Join-Path $PSScriptRoot '..')
$env:PYTHONPATH = (Join-Path (Get-Location) '.local/product/deps')
.venv/Scripts/python.exe -B -c "import websockets, python_multipart"
if ($LASTEXITCODE) { throw 'Install product extras with python -m pip --python .venv/Scripts/python.exe install --target .local/product/deps -r requirements/product-http.txt' }
if ($PhoneIP) {
    $ip = [ipaddress]::Parse($PhoneIP)
    if ($ip.AddressFamily -ne 'InterNetwork' -or $ip.ToString() -ne $PhoneIP -or
        $PhoneIP -notmatch '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)') { throw 'Use a private IPv4 address' }
    $tls = Join-Path (Get-Location) '.local/product/tls'
    New-Item -ItemType Directory -Force -Path $tls | Out-Null
    $cert = Join-Path $tls "$PhoneIP.crt"
    $key = Join-Path $tls "$PhoneIP.key"
    if (!(Test-Path -LiteralPath $cert) -and !(Test-Path -LiteralPath $key)) {
        $openssl = Join-Path $env:ProgramFiles 'Git/usr/bin/openssl.exe'
        & $openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -noenc -days 30 -subj "/CN=$PhoneIP" -addext "subjectAltName=IP:$PhoneIP" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth" -keyout $key -out $cert
        if ($LASTEXITCODE) { throw 'TLS certificate creation failed' }
    }
    .venv/Scripts/python.exe -B -m backend.product_server --phone $PhoneIP
} else {
    .venv/Scripts/python.exe -B -m backend.product_server
}
