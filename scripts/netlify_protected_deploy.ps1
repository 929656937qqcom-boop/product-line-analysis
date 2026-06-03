param(
    [Parameter(Mandatory = $true)]
    [string]$HtmlPath,

    [Parameter(Mandatory = $true)]
    [string]$DeployDir,

    [string]$SiteId = "",
    [string]$SiteName = "",
    [string]$Message = "Deploy static report",
    [switch]$Preview
)

$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
$Html = Resolve-Path $HtmlPath
$DeployPath = New-Item -ItemType Directory -Force -Path $DeployDir

Copy-Item -LiteralPath $Html.Path -Destination (Join-Path $DeployPath.FullName "index.html") -Force

$NetlifyToml = @"
[build]
  publish = "."
  command = ""
"@
[System.IO.File]::WriteAllText(
    (Join-Path $DeployPath.FullName "netlify.toml"),
    $NetlifyToml,
    (New-Object System.Text.UTF8Encoding($false))
)

$HeadersPath = Join-Path $DeployPath.FullName "_headers"
if (Test-Path -LiteralPath $HeadersPath) {
    Remove-Item -LiteralPath $HeadersPath -Force
}

$Netlify = Join-Path $Root ".\node_modules\.bin\netlify.cmd"
if (-not (Test-Path -LiteralPath $Netlify)) {
    throw "Netlify CLI not found. Run `npm install` in $Root first."
}

Push-Location $DeployPath.FullName
try {
    if ([string]::IsNullOrWhiteSpace($SiteId)) {
        if ([string]::IsNullOrWhiteSpace($SiteName)) {
            throw "Provide either -SiteId or -SiteName."
        }
        & $Netlify sites:create --name $SiteName
        $StatePath = Join-Path $DeployPath.FullName ".netlify\state.json"
        if (-not (Test-Path -LiteralPath $StatePath)) {
            throw "Site was created, but .netlify/state.json was not found. Re-run with -SiteId."
        }
        $State = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
        $SiteId = $State.siteId
    }

    $DeployArgs = @("deploy", "--dir", ".", "--site", $SiteId, "--message", $Message)
    if (-not $Preview) {
        $DeployArgs = @("deploy", "--prod", "--dir", ".", "--site", $SiteId, "--message", $Message)
    }

    $ErrorActionPreference = "Continue"
    & $Netlify @DeployArgs
    $Code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"

    if ($Code -ne 0) {
        throw "Netlify deploy failed. Check output above."
    }
}
finally {
    Pop-Location
}
