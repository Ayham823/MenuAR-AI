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
.venv/Scripts/python.exe -B -m backend.product_server
