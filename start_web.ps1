$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Join-Path $PSScriptRoot 'web')
python -m streamlit run app.py --server.address 127.0.0.1
