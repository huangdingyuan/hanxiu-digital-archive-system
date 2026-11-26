# 汉绣工序数字档案与可视化展示平台 · 宝塔服务器部署指南

> 部署方式：Docker Compose（与本地开发环境完全一致的镜像与配置，仅端口/安全策略按服务器收紧）

## 一、服务器要求

| 项 | 要求 |
|---|---|
| 系统 | CentOS 7+ / Ubuntu 20+（宝塔面板已安装） |
| 内存 | **≥ 4G**（2G 必须加 2G swap，见文末常见问题） |
| 磁盘 | ≥ 20G（镜像 + BGE 模型 + 数据） |
| 网络 | 可访问公网（拉取镜像、从 hf-mirror 下载模型） |
| 宝塔 | 软件商店安装 **Docker / Docker管理器** |

安全组 / 防火墙只放行：`22 / 80 / 443`。
**3306、8080 一律不对公网开放**（配置已强制：MySQL 无端口映射，Web 只监听 127.0.0.1）。

## 二、上传与解压

把 `hanxiu-deploy.zip` 上传到服务器（宝塔文件管理或 scp），解压到：

```
/www/hanxiu
```

解压后结构：

```
/www/hanxiu
├── docker-compose.yml      # 服务器版（MySQL 无公网端口、强密码强制）
├── .env.example            # 部署变量模板
├── DEPLOY-SERVER.md        # 本文档
├── backend/                # 后端源码 + Dockerfile（不含 .env）
└── frontend/               # 前端源码 + Dockerfile（不含 node_modules）
```

## 三、配置（两处必改）

### 1. 根目录 `.env`

```bash
cd /www/hanxiu
cp .env.example .env
vi .env        # 修改 MYSQL_ROOT_PASSWORD 为强密码
```

### 2. 后端 `backend/.env`

```bash
cp backend/.env.example backend/.env
# 生成 JWT 密钥
openssl rand -hex 32
vi backend/.env   # 填入 JWT_SECRET、LLM_BASE_URL、LLM_API_KEY、LLM_MODEL
```

> `DB_*` 数据库变量由 docker-compose 自动注入，不要在 backend/.env 里重复配置。

## 四、启动

```bash
cd /www/hanxiu
docker compose up -d --build
```

首次启动耗时说明：
- 构建镜像：约 3-8 分钟（拉取 pip/npm 依赖，视网络而定）
- backend 健康检查前会**自动下载 BGE 嵌入模型（约 400MB，走国内 hf-mirror）并重建知识库**，整体验证约 5-10 分钟

观察进度：

```bash
docker compose ps                 # 三个容器 Up (healthy) 即成功
docker logs -f hanxiu-backend     # 看到 "Application startup complete" 即就绪
```

验证：

```bash
curl -I http://127.0.0.1:8080     # HTTP/1.1 200 OK
```

## 五、宝塔建站（域名 + HTTPS）

1. 宝塔 → **网站** → 添加站点（填域名，不建数据库）
2. 站点设置 → **反向代理** → 添加：
   - 目标 URL：`http://127.0.0.1:8080`
   - 发送域名：`$host`
3. 站点设置 → **SSL** → Let's Encrypt 申请证书 → 开启强制 HTTPS

至此访问 `https://你的域名` 即可使用平台。
默认管理员 `admin / admin123`，**登录后请立即在系统设置中修改密码**。

## 六、日常运维

```bash
cd /www/hanxiu

docker compose ps                      # 服务状态
docker logs --tail 100 hanxiu-backend  # 后端日志
docker compose restart backend         # 重启后端
docker compose up -d --build           # 更新代码后重建

# 数据库备份（建议宝塔计划任务每天执行）
docker exec hanxiu-mysql sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" hanxiu_archive' | gzip > /www/backup/hanxiu_$(date +%F).sql.gz

# 恢复
gunzip < xxx.sql.gz | docker exec -i hanxiu-mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" hanxiu_archive'

# 多媒体文件备份：直接打包 /www/hanxiu/backend/uploads
```

RAG 知识库在档案变更后会自动增量重建；如需强制重建：
后台登录 → 系统设置 → 知识库 → 重建（或 `POST /api/qa/kb/rebuild`）。

## 七、常见问题

**1. 内存不足，容器被杀（backend 反复重启）**
```bash
free -h
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
```

**2. 模型下载失败 / 卡住**：确认 `.env` 中 `HF_ENDPOINT=https://hf-mirror.com`；重试 `docker compose restart backend`（有 `hf_cache` 卷，已下载部分不会重复下载）。

**3. 端口 8080 被占用**：改 `.env` 中 `WEB_PORT=8090`，`docker compose up -d`，同步修改 Nginx 反代目标。

**4. 首次登录 502**：backend 还在下载/加载模型，`docker compose ps` 等待 healthy 即可。

**5. 想临时查数据库**：`docker exec -it hanxiu-mysql mysql -uroot -p hanxiu_archive`（不要为此开放 3306 端口）。
