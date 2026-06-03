$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")

& (Join-Path $Root "deploy\deploy_color_gel_report.ps1")
