# 部署手册

汉绣工序数字档案与可视化展示平台 — 环境要求、开发部署、生产部署与常见问题。

## 一、环境要求

| 组件 | 要求 | 说明 |
| --- | --- | --- |
| Python | 3.10+（推荐 3.10–3.12） | 向量库 Chroma 为纯 Python 包，无版本硬限制 |
| Node.js | 18+ | 前端 Vite 5 构建 |
| MySQL | 5.7+ 或 8.0 | 库名 `hanxiu_archive`，后端启动时自动建库建表灌种子 |
| DeepSeek API Key | 可选 | 不配置时门户智能问答不可用，其余功能正常 |
| BGE 嵌入模型 | 可选 | `BAAI/bge-small-zh-v1.5`，首次使用自动下载；不可用时回退 TF-IDF |

## 二、后端部署

### 1. 安装依赖

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux / macOS
pip install -r requirements.txt
```

### 2. 配置 backend/.env

`.env` 不存在时程序使用内置默认值；生产环境请显式创建并修改。完整配置项（键名以 `backend/app/config.py` 为准）：

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `DB_HOST` | `127.0.0.1` | MySQL 地址 |
| `DB_PORT` | `3306` | MySQL 端口 |
| `DB_USER` | `root` | 数据库用户名 |
| `DB_PASSWORD` | （空） | 数据库密码。本机 root 通常非空，**必须配置**，否则启动即连接失败 |
| `DB_NAME` | `hanxiu_archive` | 库名，不存在时自动创建 |
| `JWT_SECRET` | 内置默认值 | JWT 签名密钥，生产环境务必替换为强随机串 |
| `JWT_EXPIRE_HOURS` | `24` | 令牌有效期（小时） |
| `LLM_BASE_URL` | `https://api.deepseek.com` | DeepSeek 接口地址 |
| `LLM_API_KEY` | （空） | DeepSeek API Key，智能问答必需 |
| `LLM_MODEL` | `deepseek-v4-flash` | 对话模型 |
| `RAG_TOP_K` | `8` | 检索召回条数 |
| `EMBED_DIM` | `512` | 嵌入向量维度 |
| `RAG_EMBED_BACKEND` | `auto` | `auto`：BGE 可用则用、否则回退 TF-IDF；可强制 `bge` / `legacy` |
| `UPLOAD_DIR` | `./uploads` | 上传文件目录，启动时自动创建 |
| `MEDIA_MAX_MB` | `500` | 单文件上传上限（MB） |

### 3. 启动

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 首次启动自动创建数据库、建表并灌入种子数据（含测试账号与示例菜单），无需手动执行 SQL。
- 接口文档：<http://127.0.0.1:8000/docs>
- 上传的媒体文件由 `/uploads` 静态路由对外提供。

## 三、前端部署

```bash
cd frontend
npm install
npm run dev          # 开发模式，http://localhost:5173
npm run build        # 生产构建，产物在 dist/
npm run preview      # 本地预览构建产物
```

- 开发模式下 Vite 将 `/api`、`/uploads` 代理到 `http://127.0.0.1:8000`（见 `frontend/vite.config.js`），前端无需额外配置跨域。
- 请先启动后端再访问页面，否则登录与数据接口不可用。

## 四、Docker 部署（推荐）

### 1. 前置条件
- Docker Engine 24+ 与 Compose v2（Docker Desktop 已内置）
- 首次构建会安装 PyTorch 等依赖并下载 BGE 模型，耗时较长且占用磁盘，请预留网络与空间

### 2. 一键启动
在项目根目录执行：

```bash
docker compose up -d --build
```

启动完成后访问 <http://localhost:8080>（默认端口，可用 `WEB_PORT` 覆盖）。服务编排见 [docker-compose.yml](../docker-compose.yml)：

| 服务 | 容器 | 端口 | 说明 |
| --- | --- | --- | --- |
| mysql | hanxiu-mysql | `127.0.0.1:3307 → 3306` | 仅本机可连，数据存 `mysql_data` 卷 |
| backend | hanxiu-backend | 不对外暴露 | 由前端 Nginx 反代 `/api`、`/uploads` |
| frontend | hanxiu-frontend | `8080 → 80` | Vue 构建产物 + 反向代理 |

后端健康检查通过后前端才启动；MySQL 初始化完成前后端不会连接。

### 3. 可选配置
在项目根目录新建 `.env`（Compose 自动读取）即可覆盖默认值：

```dotenv
WEB_PORT=8080
MYSQL_PORT=3307
MYSQL_ROOT_PASSWORD=请改成强密码
DB_NAME=hanxiu_archive
HF_ENDPOINT=https://hf-mirror.com
```

- `MYSQL_ROOT_PASSWORD` 同时作为后端 `DB_PASSWORD`，只需改一处。
- DeepSeek 密钥、JWT 密钥仍写在 `backend/.env`，Compose 通过 `env_file` 注入。
- 数据卷已初始化后再改 `MYSQL_ROOT_PASSWORD` 不会生效，需 `docker compose down -v` 重建或进容器手动改密。

### 4. 常用命令

| 操作 | 命令 |
| --- | --- |
| 首次部署 / 全量更新 | `docker compose up -d --build` |
| 只重建后端（改后端代码） | `docker compose up -d --build backend` |
| 查看服务与健康状态 | `docker compose ps` |
| 跟踪后端日志 | `docker compose logs -f backend` |
| 重启单个服务 | `docker compose restart backend` |
| 进入后端容器 | `docker compose exec backend bash` |
| 停止并保留数据 | `docker compose down` |
| 停止并清空数据库/模型缓存 | `docker compose down -v` |

### 5. 数据持久化
- 数据库：命名卷 `mysql_data`
- BGE 模型缓存：命名卷 `hf_cache`（删除后下次启动需重新下载）
- 上传文件：宿主机 `backend/uploads`
- 向量库：宿主机 `backend/app/rag/kb_store`

备份时导出 `hanxiu_archive` 数据库，并复制 `backend/uploads` 与 `backend/app/rag/kb_store` 两个目录。

## 五、生产部署提示

1. **后端进程**：使用多 worker 启动并交由进程守护托管：
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
   ```
   Linux 用 systemd / supervisor，Windows 用 NSSM 注册为服务。注意：登录限流为进程内存计数，多 worker 时限流按进程各自独立。

2. **前端静态托管**：`npm run build` 后将 `dist/` 交给 Nginx，`/api` 与 `/uploads` 反向代理到后端：
   ```nginx
   server {
       listen 80;
       root /var/www/hanxiu/dist;
       location /api/     { proxy_pass http://127.0.0.1:8000; }
       location /uploads/ { proxy_pass http://127.0.0.1:8000; }
       location /         { try_files $uri $uri/ /index.html; }
   }
   ```

3. **CORS**：后端白名单写死在 `backend/app/main.py` 的 `CORSMiddleware(allow_origins=...)`（当前仅放行 `localhost:5173` / `127.0.0.1:5173`）。前端改用其他域名或端口部署时，需同步修改此白名单。

4. **安全**：替换 `JWT_SECRET` 为强随机值；数据库使用专用账号而非 root；定期备份 `hanxiu_archive` 与 `UPLOAD_DIR` 目录。

## 六、常见问题

### 1. 启动报数据库连接失败
- **现象**：后端启动时抛出 MySQL 连接错误（Access denied / 连接被拒绝）。
- **原因**：本机 MySQL root 密码可能非空，而 `backend/.env` 中未配置 `DB_PASSWORD`（默认值为空）。
- **解决**：在 `backend/.env` 中填写正确的 `DB_PASSWORD`（以及 `DB_HOST`/`DB_PORT`/`DB_USER`）后重启。

### 2. 报 Unsupported character encoding 错误
- **现象**：连接数据库时报 `Unsupported character encoding` 之类错误。
- **原因**：数据库连接 URL 中使用了 JDBC 风格的 `characterEncoding=utf8` 参数，SQLAlchemy + PyMySQL 不认识该参数名。
- **解决**：URL 参数必须使用 `charset=utf8mb4`。`config.py` 中的 `db_url` / `db_url_with_db` 已内置该参数，请勿手工改成 `characterEncoding=...`。

### 3. 启动报 ModuleNotFoundError: No module named 'openpyxl'
- **现象**：启动后端时导入 `app.routers.stats` 失败，提示缺少 openpyxl。
- **原因**：统计报表 Excel 导出依赖 openpyxl，但 `backend/requirements.txt` 中未列出该包。
- **解决**：手动安装 `pip install openpyxl`，并建议将其补充进 `requirements.txt`。

### 4. BGE 模型首次下载缓慢或失败
- **现象**：首次启动问答/重建知识库时卡在下载 `BAAI/bge-small-zh-v1.5`，或下载超时报错。
- **原因**：Hugging Face 官方源在国内网络访问不稳定。
- **解决**：设置镜像后重试：`set HF_ENDPOINT=https://hf-mirror.com`（Windows）或 `export HF_ENDPOINT=https://hf-mirror.com`（Linux/macOS）。若仍无法下载，在 `backend/.env` 中设 `RAG_EMBED_BACKEND=legacy`，使用 TF-IDF 检索兜底，问答功能不受影响。

### 5. 上传文件返回 400
- **现象**：后台上传图片/音视频时接口返回 400，提示文件类型不合法。
- **原因**：上传接口做了魔数（文件头字节）白名单校验，仅改扩展名伪造的文件会被直接拒绝。
- **解决**：上传真实格式文件；如需扩展支持的格式类型，修改 `backend/app/upload_guard.py` 中的魔数白名单。

### 6. 重新执行种子 SQL 时菜单数据异常
- **现象**：手工向 `sys_menu` 等表重复灌数据时出现主键冲突或数据错乱。
- **原因**：此类种子 INSERT 未显式指定主键 id 时，自增值不稳定，重复执行会导致重复插入。
- **解决**：种子 INSERT 需显式主键（项目内置的 `seed.py` 已按此处理）；手工执行 SQL 时请为每一行显式指定 id，并先清理旧数据。

### 7. 向量检索回退 TF-IDF
- **现象**：知识库状态接口显示 `embed_backend=legacy`，检索精度下降。
- **原因**：BGE 模型未就绪（首次运行尚在下载，或内存不足加载失败）。
- **解决**：首次启动后等待模型预热完成（日志出现「RAG 模型预热完成」）；或在 `.env` 中显式设 `RAG_EMBED_BACKEND=bge`。

### 8. 前端页面能打开但请求全部失败
- **现象**：开发模式下登录/接口报网络错误或跨域错误。
- **原因**：后端未启动，或前端访问端口/域名不在后端 CORS 白名单内。
- **解决**：先启动后端（8000 端口）；更换部署地址时按「五、生产部署提示」第 3 条更新 `main.py` 的 CORS 白名单。
