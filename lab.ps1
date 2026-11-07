# Usage: .\lab.ps1 trace [options…]
python (Join-Path $PSScriptRoot 'tools\agentlab_trace.py') @($args | Select-Object -Skip 1); exit $LASTEXITCODE
