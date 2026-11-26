# ============================================================
# 汉绣平台部署包打包脚本（在本机 Windows 上运行）
# 产物：deploy/hanxiu-deploy.zip —— 上传服务器解压即用
# 排除：依赖目录、构建产物、密钥文件、本地模型/向量库/上传文件
# 注意：路径一律用正斜杠，避免转义序列被执行环境误处理
# ============================================================
$ErrorActionPreference = "Stop"
$root    = Split-Path -Parent $PSScriptRoot          # d:/毕业设计
$stage   = Join-Path $env:TEMP "hanxiu-deploy"
$zipPath = Join-Path $PSScriptRoot "hanxiu-deploy.zip"

# 0) 清理旧现场（递归删除偶发残留，重试一次）
if (Test-Path $stage) {
    try { Remove-Item $stage -Recurse -Force }
    catch { Start-Sleep -Seconds 2; Remove-Item $stage -Recurse -Force }
}
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
New-Item -ItemType Directory -Path $stage -Force | Out-Null

# 1) 后端：排除虚拟环境/缓存/密钥/向量库/上传内容（保留目录本身）
$bArgs = @("/E", "/NFL", "/NDL", "/NJH", "/NJS",
    (Join-Path $root "backend"), (Join-Path $stage "backend"),
    "/XD", (Join-Path $root "backend/.venv"),
    "/XD", (Join-Path $root "backend/app/rag/kb_store"),
    "/XD", (Join-Path $root "backend/uploads"),
    "/XF", (Join-Path $root "backend/.env"))
robocopy @bArgs | Out-Null
if ($LASTEXITCODE -ge 8) { throw "后端复制失败 (exit=$LASTEXITCODE)" }

# __pycache__ / *.pyc 各级目录都可能出现，复制后直接删除
$pycache = Get-ChildItem (Join-Path $stage "backend") -Recurse -Directory -Filter "__pycache__" |
    Select-Object -ExpandProperty FullName
foreach ($p in $pycache) { Remove-Item -LiteralPath $p -Recurse -Force }
$pyc = Get-ChildItem (Join-Path $stage "backend") -Recurse -File -Filter "*.pyc" |
    Select-Object -ExpandProperty FullName
foreach ($p in $pyc) { Remove-Item -LiteralPath $p -Force }
New-Item -ItemType Directory -Path (Join-Path $stage "backend/uploads")          -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $stage "backend/app/rag/kb_store") -Force | Out-Null
Copy-Item (Join-Path $PSScriptRoot "backend.env.example") (Join-Path $stage "backend/.env.example")

# 2) 前端：排除依赖与构建产物（服务器上容器内重新构建）
$fArgs = @("/E", "/NFL", "/NDL", "/NJH", "/NJS",
    (Join-Path $root "frontend"), (Join-Path $stage "frontend"),
    "/XD", (Join-Path $root "frontend/node_modules"),
    "/XD", (Join-Path $root "frontend/dist"),
    "/XF", (Join-Path $root "frontend/.env"))
robocopy @fArgs | Out-Null
if ($LASTEXITCODE -ge 8) { throw "前端复制失败 (exit=$LASTEXITCODE)" }

# 3) 服务器版 compose 与配置模板
Copy-Item (Join-Path $PSScriptRoot "docker-compose.server.yml") (Join-Path $stage "docker-compose.yml")
Copy-Item (Join-Path $PSScriptRoot "env.server.example")        (Join-Path $stage ".env.example")

# 4) 部署文档
Copy-Item (Join-Path $PSScriptRoot "DEPLOY-SERVER.md") (Join-Path $stage "DEPLOY-SERVER.md")

# 5) 压缩
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zipPath -Force
$sizeMB = [math]::Round((Get-Item $zipPath).Length / 1MB, 1)
Write-Output "打包完成: $zipPath ($sizeMB MB)"
Write-Output "临时目录（校验用）: $stage"
exit 0
