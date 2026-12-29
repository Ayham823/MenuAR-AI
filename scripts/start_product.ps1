$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../frontend/product')
$env:VITE_SERVICES = 'http'
$env:VITE_API_BASE_URL = '/product/v1'
node --input-type=module -e "import {build} from 'vite'; await build({build:{outDir:'../../.local/product/ui',copyPublicDir:true,emptyOutDir:false}})"
if ($LASTEXITCODE) { throw 'UI build failed' }
Set-Location (Join-Path $PSScriptRoot '..')
.venv/Scripts/python.exe -B -m backend.product_server
