# Netlify 内部报告共享流程

## 当前彩胶报告一键部署

在 PowerShell 里运行：

```powershell
cd "C:\Users\it\Documents\New project 6"
.\deploy\deploy_color_gel_report.ps1
```

部署脚本会自动完成：

- 把当前 `bt_analysis_v1_m1_m2_report.html` 复制到部署目录 `deploy/bt-color-gel-report/index.html`
- 写入 Netlify 静态配置 `netlify.toml`
- 调用 Netlify CLI 上传到生产站点

## 新报告复用方式

如果以后有新的 HTML 报告，可以复用通用脚本：

```powershell
cd "C:\Users\it\Documents\New project 6"
.\scripts\netlify_protected_deploy.ps1 `
  -HtmlPath "C:\path\to\your_report.html" `
  -DeployDir "C:\path\to\deploy-folder" `
  -SiteName "your-netlify-site-name" `
  -Message "Deploy report"
```

已存在 Netlify 站点时，优先使用 `-SiteId`：

```powershell
.\scripts\netlify_protected_deploy.ps1 `
  -HtmlPath "C:\path\to\your_report.html" `
  -DeployDir "C:\path\to\deploy-folder" `
  -SiteId "your-site-id"
```

## 注意

这个方案是轻量发布，不额外加账号密码。适合你本人确认后，把报告快速发到 Netlify 站点。更严格的场景再考虑 Netlify Team Login、SSO 或公司内网权限。
