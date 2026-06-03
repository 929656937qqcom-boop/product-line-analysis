$Root = Resolve-Path (Join-Path $PSScriptRoot "..")

& (Join-Path $Root "scripts\netlify_protected_deploy.ps1") `
  -HtmlPath (Join-Path $Root "bt_color_gel_template_v8_aligned.html") `
  -DeployDir (Join-Path $Root "deploy\bt-color-gel-report") `
  -SiteId "dd3ec5fd-137c-4ece-94ca-6eda59d10c16" `
  -Message "Deploy BT color gel template v8 aligned"
