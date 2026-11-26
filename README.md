# 汉绣工序数字档案与可视化展示平台（hanxiu-digital-archive-system）

面向国家级非物质文化遗产「汉绣」的工序数字档案管理系统。围绕汉绣十二道核心工序、针法技艺与传承人资料，提供档案著录、多媒体管理、数据可视化与基于 RAG 的智能问答能力，助力汉绣技艺的数字化保护、传承与展示。

## 功能特性

### 门户端（对外展示）
- **首页**：汉绣文化概览与核心数据看板
- **工序档案**：十二道工序的完整著录（工具材料 / 操作要领 / 注意事项），支持按阶段筛选与详情浏览
- **针法技艺**：27 种针法的分类展示与纹样关联
- **纹样库 / 传承人**：纹样与传承人档案检索
- **可视化大屏**：基于 ECharts 的工序工时、针法分布等多维图表
- **智能问答**：基于 RAG（检索增强生成）的汉绣知识问答，答案附引用来源
- **多媒体预览**：图片 / 视频 / 音频等非遗数字资源的在线预览

### 管理端（后台管理）
- **仪表盘**：档案数量、媒体资源、问答调用等运营统计
- **档案管理**：工序、针法、纹样、传承人、多媒体资源的增删改查与批量导入（Excel）
- **工序关联维护**：工序—针法—纹样的多对多关联著录
- **口述档案**：传承人口述史文本管理，内容自动进入 RAG 知识库
- **系统设置**：用户与角色管理、操作日志审计、RAG 参数配置

### 安全与工程化
- JWT 认证 + 基于角色（admin / editor / viewer）的权限控制
- 统一响应结构与全局异常处理，安全响应头（X-Frame-Options 等）
- 上传文件类型 / 大小校验，接口限流
- 操作日志审计

## 技术栈

| 层次 | 技术 |
|------|------|
| 前端 | Vue 3 + Vite + Vue Router + Pinia + Element Plus + ECharts |
| 后端 | Python FastAPI + SQLAlchemy 2.0 + Pydantic v2 |
| 数据库 | MySQL 8.0（utf8mb4） |
| 智能问答 | LangChain + ChromaDB 向量库 + BGE 句向量模型（sentence-transformers）+ BM25 混合检索 |
| 认证 | PyJWT + bcrypt |
| 部署 | Docker Compose（MySQL / FastAPI / Nginx 三容器编排） |

## 项目结构

```
hanxiu-digital-archive-system
├── backend/                # FastAPI 后端
│   ├── app/
│   │   ├── main.py         # 应用入口（路由注册、中间件、静态资源）
│   │   ├── config.py       # 配置（pydantic-settings）
│   │   ├── database.py     # 数据库连接与建表
│   │   ├── models.py       # SQLAlchemy ORM 模型（10 张核心表）
│   │   ├── schemas.py      # Pydantic 请求/响应模型
│   │   ├── security.py     # JWT 与密码哈希
│   │   ├── seed.py         # 种子数据（12 道工序 / 27 种针法 / 纹样 / 传承人）
│   │   ├── routers/        # 路由：auth / processes / archives / media / stats / qa / system
│   │   └── rag/            # RAG 问答：embedding / kb / llm（含 Chroma 向量库数据）
│   ├── tests/              # 系统测试与 RAG 评测脚本
│   └── Dockerfile
├── frontend/               # Vue 3 前端
│   ├── src/
│   │   ├── views/portal/   # 门户页面：首页 / 工序档案 / 可视化 / 智能问答
│   │   ├── views/admin/    # 管理页面：仪表盘 / 各类档案管理 / 系统设置
│   │   ├── layout/         # 门户布局
│   │   ├── router/         # 路由与登录守卫
│   │   └── stores/         # Pinia 状态（认证）
│   ├── nginx.conf          # Nginx 配置（反代 /api 与 /uploads）
│   └── Dockerfile
├── deploy/                 # 服务器部署物料
│   ├── DEPLOY-SERVER.md    # 服务器部署手册
│   ├── docker-compose.server.yml
│   ├── env.server.example  # 环境变量样例
│   └── pack.ps1            # 打包上传脚本
├── docker-compose.yml      # 本地一键启动（MySQL + 后端 + 前端）
└── README.md
```

## 快速开始

### 方式一：Docker Compose 一键启动（推荐）

前置要求：Docker Desktop（或 Docker Engine + Compose v2）。

```bash
# 1. 准备后端环境变量
cp deploy/backend.env.example backend/.env   # 按需修改 LLM API Key 等配置

# 2. 启动全部服务
docker compose up -d --build
```

启动完成后：

| 服务 | 地址 |
|------|------|
| 门户 / 管理端 | http://localhost:8080 |
| 后端 API | http://localhost:8000（容器内网，经前端反代访问） |
| MySQL | 127.0.0.1:3307（端口可用 `MYSQL_PORT` 环境变量调整） |

> 说明：后端首次启动会从 hf-mirror.com 下载 BGE 句向量模型并构建知识库，预热时间较长（healthcheck 已预留 180s），请耐心等待。

### 方式二：本地开发调试

```bash
# 后端（需 Python 3.10+ 与本地 MySQL 8.0）
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# 前端（需 Node.js 18+）
cd frontend
npm install
npm run dev                     # http://localhost:5173，已配置 /api、/uploads 代理
```

### 默认账号

系统首次启动自动写入种子数据（12 道工序、27 种针法、纹样、传承人、多媒体与口述档案）。

| 角色 | 账号 | 密码 | 权限 |
|------|------|------|------|
| 管理员 | `admin` | `admin123` | 全部功能 + 用户管理 |
| 档案著录员 | `editor` | `editor123` | 档案增删改查 |
| 普通访客 | `viewer` | `viewer123` | 只读 |

> 生产环境部署后请立即修改默认密码。

## 服务器部署

`deploy/` 目录提供了面向云服务器的完整部署物料，详见 [deploy/DEPLOY-SERVER.md](deploy/DEPLOY-SERVER.md)：

1. 使用 `deploy/pack.ps1` 打包项目
2. 上传服务器后使用 `deploy/docker-compose.server.yml` 启动
3. 参考 `deploy/env.server.example` / `deploy/backend.env.example` 配置环境变量（数据库密码、LLM API Key、端口等）

## 智能问答（RAG）说明

- **知识来源**：工序著录元数据、针法说明、传承人档案与口述史文本
- **检索策略**：BGE 向量语义检索（ChromaDB）+ BM25 关键词检索的混合召回
- **生成**：接入 OpenAI 兼容接口的 LLM（通过 `backend/.env` 配置），回答附带引用来源
- **评测**：`backend/tests/rag_eval.py` 提供检索质量评测脚本

## License

本项目仅用于学习与非遗数字化保护研究。
