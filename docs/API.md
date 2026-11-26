# 汉绣工序数字档案平台 · 后端 API 文档

> 版本 1.0.0 · 基于 FastAPI，与 `http://127.0.0.1:8000/openapi.json` 同步生成，权限信息对照 `backend/app/routers/*.py` 源码整理。

## 目录

- [统一约定](#统一约定)
- [角色权限矩阵](#角色权限矩阵)
- [1. 认证 /auth](#1-认证-auth)
- [2. 工序档案 /processes](#2-工序档案-processes)
- [3. 针法档案 /needles](#3-针法档案-needles)
- [4. 纹样档案 /patterns](#4-纹样档案-patterns)
- [5. 传承人 /inheritors](#5-传承人-inheritors)
- [6. 多媒体资源 /media](#6-多媒体资源-media)
- [7. 数据统计 /stats](#7-数据统计-stats)
- [8. 智能问答 /qa](#8-智能问答-qa)
- [9. 系统管理 /system 与用户管理 /users](#9-系统管理-system-与用户管理-users)
- [10. 根路由](#10-根路由)

---

## 统一约定

### Base URL

```
http://127.0.0.1:8000
```

所有业务接口前缀为 `/api`，如 `/api/auth/login`、`/api/processes`。

### 响应包装

除文件下载（导出、流媒体）与 SSE 流外，所有接口返回统一 JSON 包装：

```json
{ "code": 0, "message": "success", "data": ... }
```

- `code`：`0` 表示成功，非 `0` 表示业务失败；
- `message`：提示信息，默认 `success`，写操作会返回中文提示（如"创建成功"）；
- `data`：业务数据，可为对象、数组或 `null`。

**分页响应**：`data` 固定为 `{ "items": [...], "total": 总条数 }`。

**错误响应**：参数校验失败、未登录、权限不足、资源不存在等通过 HTTP 状态码表达（`401 / 403 / 404 / 422 / 429`），响应体为 FastAPI 默认格式 `{ "detail": "错误说明" }`。

### 认证方式

JWT（HS256），由登录接口签发，默认有效期 **24 小时**。Payload 包含 `sub`（用户 ID）、`username`、`role`、`exp`。

请求头携带：

```
Authorization: Bearer <token>
```

> 兼容：媒体播放等不便设置请求头的场景，支持查询参数传 token，如 `GET /api/media/1/stream?token=<jwt>`。

### 通用错误码

| 状态码 | 场景 |
|---|---|
| 401 | 未登录 / 令牌缺失、过期、无效 |
| 403 | 已登录但角色不在该接口允许范围内 |
| 404 | 资源不存在 |
| 400 | 业务校验失败（如非法状态流转、文件类型不符） |
| 422 | 请求参数校验失败（Pydantic） |
| 429 | 登录失败次数过多触发 IP 限流锁定 |

### 登录限流

IP 维度内存限流：**5 分钟窗口内登录失败达 5 次，锁定该 IP 5 分钟**，期间返回 429；登录成功即清空记录。

---

## 角色权限矩阵

角色三种：`admin`（管理员）、`editor`（著录员）、`viewer`（查看者）。权限语义：

- **R 查询**：列表 / 详情 / 统计 / 会话 / 问答 / 转录导出 —— 所有已登录角色；
- **C/U 编辑**：新建、修改、状态流转、上传、分句保存 —— admin + editor；
- **D 删除**：删除档案 —— 仅 admin；
- **A 管理**：用户、日志、系统配置 —— 仅 admin。

| 模块 | 操作 | admin | editor | viewer | 未登录 |
|---|---|:---:|:---:|:---:|:---:|
| 认证 | 登录 / 公开配置 / 知识库状态 | ✅ | ✅ | ✅ | ✅ |
| 认证 | 当前用户 / 修改密码 | ✅ | ✅ | ✅ | ❌ |
| 工序/针法/纹样/传承人 | 查询 | ✅ | ✅ | ✅ | ❌ |
| 工序/针法/纹样/传承人 | 新建 / 修改 / 状态流转 | ✅ | ✅ | ❌ | ❌ |
| 工序/针法/纹样/传承人 | 删除 | ✅ | ❌ | ❌ | ❌ |
| 多媒体 | 查询 / 播放 / 转录导出 | ✅ | ✅ | ✅ | ❌ |
| 多媒体 | 上传 / 修改 / 分句保存 | ✅ | ✅ | ❌ | ❌ |
| 多媒体 | 删除 | ✅ | ❌ | ❌ | ❌ |
| 统计 | 五类统计视图查询 | ✅ | ✅ | ✅ | ❌ |
| 统计 | Excel 报表导出 / 工序导出 | ✅ | ✅ | ❌ | ❌ |
| 问答 | 会话 / 消息 / SSE 提问 | ✅ | ✅ | ✅ | ❌ |
| 问答 | 知识库重建 | ✅ | ✅ | ❌ | ❌ |
| 系统 | 操作日志 / 配置 / 用户管理 | ✅ | ❌ | ❌ | ❌ |
| 系统 | 通用图片上传 | ✅ | ✅ | ✅ | ❌ |

---

## 1. 认证 /auth

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| POST | `/api/auth/login` | 登录获取 JWT（IP 限流） | 公开 |
| GET | `/api/auth/me` | 获取当前登录用户信息 | 登录 |
| PUT | `/api/auth/password` | 修改当前用户密码 | 登录 |

### POST /api/auth/login

请求体：

```json
{ "username": "admin", "password": "123456" }
```

响应 `data`：

```json
{ "token": "eyJhbGciOi...", "user": { "id": 1, "username": "admin", "real_name": "管理员", "role": "admin" } }
```

失败：`401 用户名或密码错误`（计入限流）；`429 登录尝试过于频繁，请 5 分钟后重试`。

### PUT /api/auth/password

请求体：`{ "old_password": "...", "new_password": "..." }`，原密码错误返回 400。

---

## 2. 工序档案 /processes

十二道工序档案 CRUD、状态流转与导出。档案编号自动生成（`HX-GX-xxx`），支持分支工序（同 `seq_order` 下自动分配组内序号 `sub_seq`）。

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/processes` | 分页查询工序列表 | 登录 |
| POST | `/api/processes` | 新建工序档案 | admin / editor |
| GET | `/api/processes/export` | 导出全部工序为 CSV / XLSX | admin / editor |
| GET | `/api/processes/{pid}` | 工序详情 | 登录 |
| PUT | `/api/processes/{pid}` | 更新工序档案 | admin / editor |
| PATCH | `/api/processes/{pid}/status` | 著录状态流转 | admin / editor |
| DELETE | `/api/processes/{pid}` | 删除工序 | admin |

**GET /api/processes** 查询参数：`page`（默认 1）、`page_size`（默认 10）、`keyword`（名称/编号模糊）、`category`（分类精确）、`status`（0/1/2）。排序：按 `seq_order, sub_seq`。

**新建/更新请求体**（`ProcessIn`）：

```json
{
  "name": "劈线", "category": "准备", "seq_order": 1, "branch": "通用",
  "est_hours": 2.5, "description": "...", "recorder_id": null,
  "status": 0, "needle_ids": [1, 3]
}
```

**状态流转**（PATCH，体 `{ "status": 1 }`）：`0 草稿 → 1 待校验 → 2 已校验`，允许回退（1→0、2→1），非法流转返回 400。

### GET /api/processes/export

查询参数 `format=csv|xlsx`（默认 csv）。CSV 带 UTF-8 BOM 可直接被 Excel 识别；xlsx 为 SpreadsheetML 2003 格式。响应为附件流（`Content-Disposition: attachment; filename=processes.csv`），列：档案编号 / 工序名称 / 分类 / 分支 / 顺序 / 累计工时 / 著录状态 / 描述。

---

## 3. 针法档案 /needles

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/needles` | 分页查询针法列表 | 登录 |
| POST | `/api/needles` | 新建针法 | admin / editor |
| GET | `/api/needles/types` | 针法类型去重列表（下拉用） | 登录 |
| GET | `/api/needles/{nid}` | 针法详情 | 登录 |
| PUT | `/api/needles/{nid}` | 更新针法 | admin / editor |
| DELETE | `/api/needles/{nid}` | 删除针法（级联清理与工序、纹样的关联） | admin |

**GET 查询参数**：`page`、`page_size`、`keyword`、`type`（类型精确）、`status`。

**新建/更新请求体**（`NeedleIn`）：

```json
{ "name": "平针", "type": "基础针法", "stitch_desc": "...", "difficulty": 1, "status": 0, "pattern_ids": [2] }
```

编号自动生成（`HX-ZF-xxx`）。

---

## 4. 纹样档案 /patterns

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/patterns` | 分页查询纹样列表 | 登录 |
| POST | `/api/patterns` | 新建纹样 | admin / editor |
| GET | `/api/patterns/eras` | 时代字段去重列表（下拉用） | 登录 |
| GET | `/api/patterns/{pid}` | 纹样详情 | 登录 |
| PUT | `/api/patterns/{pid}` | 更新纹样 | admin / editor |
| DELETE | `/api/patterns/{pid}` | 删除纹样（级联清理针法关联） | admin |

**GET 查询参数**：`page`、`page_size`、`keyword`、`motif`（母题模糊）、`era`（时代精确）。

**新建/更新请求体**（`PatternIn`）：

```json
{ "name": "凤凰", "motif": "鸟兽", "era": "现代", "size_spec": "30×40cm", "color_scheme": "金红", "image_url": "/uploads/xx.png", "status": 0 }
```

编号自动生成（`HX-WY-xxx`）。

---

## 5. 传承人 /inheritors

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/inheritors` | 分页查询传承人列表 | 登录 |
| POST | `/api/inheritors` | 新建传承人 | admin / editor |
| GET | `/api/inheritors/all` | 全量传承人列表（不分页，下拉用） | 登录 |
| GET | `/api/inheritors/{iid}` | 传承人详情 | 登录 |
| PUT | `/api/inheritors/{iid}` | 更新传承人 | admin / editor |
| DELETE | `/api/inheritors/{iid}` | 删除传承人 | admin |

**GET 查询参数**：`page`、`page_size`、`keyword`（姓名/师承谱系模糊）。

**新建/更新请求体**（`InheritorIn`）：

```json
{ "name": "黄圣辉", "gender": "女", "lineage": "...", "title": "国家级代表性传承人", "bio": "...", "photo_url": "/uploads/photo_xxx.png" }
```

编号自动生成（`HX-CR-xxx`）。

---

## 6. 多媒体资源 /media

图片 / 视频 / 音频 / 口述录音的采集、著录、播放与口述分句转录。删除为逻辑删除（`deleted=1`），查询接口自动过滤。

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/media` | 分页查询资源列表 | 登录 |
| GET | `/api/media/types` | 各媒体类型数量统计 | 登录 |
| POST | `/api/media/upload` | 上传媒体文件并著录 | admin / editor |
| GET | `/api/media/{mid}` | 资源详情（可附带转录分句） | 登录 |
| PATCH | `/api/media/{mid}` | 修改著录信息 | admin / editor |
| DELETE | `/api/media/{mid}` | 删除资源（逻辑删除） | admin |
| GET | `/api/media/{mid}/stream` | 文件流式播放（支持 Range 断点） | 登录 |
| GET | `/api/media/{mid}/transcripts` | 口述转录分句列表 | 登录 |
| POST | `/api/media/{mid}/transcripts` | 保存转录分句（触发知识库重建） | admin / editor |
| GET | `/api/media/{mid}/export` | 导出口述实录文本（含时间戳） | 登录 |

**GET /api/media 查询参数**：`page`、`page_size`、`keyword`（标题/编号模糊）、`media_type`（`video`/`image`/`audio`/`oral`）、`process_id`（关联工序）。按 id 倒序。

**GET /api/media/{mid}** 查询参数：`transcripts=true` 时响应附带分句。

**PATCH 请求体**（`MediaUpdate`，均为可选字段）：`title`、`tags`、`oral_text`、`process_id`、`status`。

### POST /api/media/upload（重点接口）

`multipart/form-data`：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `file` | 文件 | 必填 | 媒体文件 |
| `title` | 字符串 | `""` | 标题，缺省取文件名 |
| `media_type` | 字符串 | `image` | `video` / `image` / `audio` / `oral` |
| `duration` | 数值 | `0` | 时长（秒），音频未填时自动解析 |
| `resolution` | 字符串 | `""` | 分辨率 |
| `device` | 字符串 | `""` | 采集设备 |
| `shot_date` | 字符串 | `""` | 采集日期（`YYYY-MM-DD`，解析失败忽略） |
| `shot_place` | 字符串 | `""` | 采集地点 |
| `tags` | 字符串 | `""` | 标签 |
| `oral_text` | 字符串 | `""` | 口述文本 |
| `process_id` | 整数 | 可空 | 关联工序 |
| `inheritor_id` | 整数 | 可空 | 关联传承人 |

**安全限制**：扩展名白名单 `.mp4 .webm .jpg .jpeg .png .gif .webp .mp3 .wav .m4a .pdf`；文件头魔数校验（声明类型与实际内容不符返回 400）；单文件上限 **500MB**（超限中断并删除已落盘文件）。编号自动生成（`HX-MT-xxx`），mp3/wav/m4a 未填时长时自动解析。响应 `data` 为著录后的资源对象。

### GET /api/media/{mid}/stream

支持 `Range` 请求头：无 Range 时返回完整文件（`Accept-Ranges: bytes`）；有 Range 时返回 **206 Partial Content**（`Content-Range: bytes start-end/total`），按 1MB 分块输出，供视频拖拽播放。

### POST /api/media/{mid}/transcripts

请求体 `{ "transcripts": [{ "start_sec": 0, "end_sec": 12.5, "text": "..." }, ...] }`。全量覆盖式保存（旧分句删除后重写，`seq` 自动编号）；自动将各句文本汇总回填 `oral_text`；`duration` 为 0 时取最后一句的 `end_sec` 回填；**保存成功后自动重建 RAG 知识库**（失败不影响接口，仅记日志）。

### GET /api/media/{mid}/export

导出 `text/plain; charset=utf-8` 附件（`{编号}_transcript.txt`），头部含标题 / 关联工序 / 设备 / 地点 / 日期 / 总时长，正文为每句 `[mm:ss - mm:ss]` 时间戳 + 文本，供归档。

---

## 7. 数据统计 /stats

五类可视化数据视图 + Excel 报表导出，全部为只读 GET。

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/stats/overview` | 总览：工序/针法/纹样/传承人/媒体数量、已校验数、待校验数、累计工时 | 登录 |
| GET | `/api/stats/process-flow` | 十二道工序流程节点（含分支）与连线 | 登录 |
| GET | `/api/stats/time-series` | 工艺时序：各工序累计工时分布、分类工时汇总 | 登录 |
| GET | `/api/stats/relation-graph` | 工序—针法—纹样关联网络图（ECharts 图谱结构） | 登录 |
| GET | `/api/stats/completion` | 著录完成度：各档案类型草稿/待校验/已校验占比 | 登录 |
| GET | `/api/stats/export` | 导出五张统计工作表 Excel 报表 | admin / editor |

响应示例（`data`）：

- `overview`：`{ "process_count": 12, "needle_count": 30, "pattern_count": 40, "inheritor_count": 8, "media_count": 100, "verified_count": 10, "pending_count": 2, "total_hours": 86.5 }`
- `process-flow`：`{ "nodes": [{ "id", "code", "name", "category", "branch", "est_hours", "status", "seq_order", "seq_display" }], "edges": [{ "source", "target" }] }`
- `relation-graph`：`{ "nodes": [{ "id": "p1"|"n1"|"w1", "name", "category", "symbolSize" }], "links": [{ "source", "target" }] }`

### GET /api/stats/export

openpyxl 生成 xlsx，五个工作表：**工序统计**（编号/名称/分支/工时/状态/完成度）、**针法统计**（编号/名称/难度/状态）、**传承人统计**（姓名/性别/级别/擅长针法）、**纹样统计**（编号/名称/时代/题材母题）、**多媒体统计**（编号/标题/类型/时长/大小/关联工序）。附件名含日期：`stats_report_YYYYMMDD.xlsx`。

---

## 8. 智能问答 /qa

RAG 知识库问答：档案内容向量化检索 + LLM 流式回答，支持多会话与历史消息。

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/qa/kb/status` | 知识库状态（片段数、嵌入后端等） | 公开 |
| POST | `/api/qa/kb/rebuild` | 手动重建知识库 | admin / editor |
| GET | `/api/qa/sessions` | 当前用户会话列表（按更新时间倒序） | 登录 |
| POST | `/api/qa/sessions` | 创建会话 | 登录 |
| DELETE | `/api/qa/sessions/{sid}` | 删除会话（级联删除消息，仅本人会话） | 登录 |
| GET | `/api/qa/sessions/{sid}/messages` | 会话历史消息（含引用） | 登录 |
| POST | `/api/qa/ask` | SSE 流式问答 | 登录 |

**POST /api/qa/sessions** 请求体 `{ "title": "新会话" }`（可省略，默认"新会话"）。

**GET /api/qa/sessions/{sid}/messages** 响应 `data`：`[{ "id", "role": "user"|"assistant", "content", "citations": [...], "created_at" }]`。

### POST /api/qa/ask（重点接口 · SSE 流式）

请求体：

```json
{ "question": "汉绣的配色有什么特点？", "session_id": 1 }
```

- `question` 必填（空串返回 400）；
- `session_id` 可省略：自动创建新会话，标题取问题前 30 字；传入时校验会话归属（非本人会话返回 404）。
- **多轮记忆**：同一 `session_id` 连续提问时，服务端自动携带该会话最近 4 轮历史消息给大模型，并做指代消解——当前问题含"它/这个/该"等指代词时，检索查询会拼接上一轮用户问题后再召回，因此支持「打底铺绣工时是多少？→ 它的分类呢？」式追问。

响应为 `text/event-stream`，每条消息均为 `data: {JSON}\n\n` 形式（JSON 内含 `event` 字段区分类型），事件顺序：

```
data: {"event": "session", "session_id": 3}          ← 会话 ID（自动建会话时必用）
data: {"event": "citations", "citations": [...]}      ← 检索引用列表

data: {"event": "thinking", "delta": "..."}           ← [可选] 推理模型思维链增量
data: {"event": "thinking_done", "seconds": 3.2}      ← [可选] 思维链结束（含耗时）

data: {"event": "answer", "delta": "汉绣"}            ← 正文增量（多次）
data: {"event": "answer", "delta": "以浓艳著称…"}

data: {"event": "error", "message": "..."}            ← [可选] LLM 调用异常

data: {"event": "done"}                               ← 结束标记（回答已入库）
```

事件说明：

| 事件 | 字段 | 说明 |
|---|---|---|
| `session` | `session_id` | 本次问答归属的会话 ID |
| `citations` | `citations` | 数组，元素 `{ source_code, source_name, field_name, relevance(相关度%), excerpt(≤120字) }` |
| `thinking` | `delta` | 推理模型思维链增量文本（前端可折叠展示） |
| `thinking_done` | `seconds` | 思维链耗时，非推理模型直接出答案时无此对事件 |
| `answer` | `delta` | 回答正文增量，前端按序拼接 |
| `error` | `message` | 出错信息，此后仍会收到 `done` |
| `done` | — | 流结束；助手消息（含引用 JSON）已持久化 |

---

## 9. 系统管理 /system 与用户管理 /users

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/api/system/logs` | 操作日志分页查询 | admin |
| GET | `/api/system/configs` | 著录规范配置（键值字典） | admin |
| PUT | `/api/system/configs` | 新增/更新一条配置 | admin |
| GET | `/api/system/public-config` | 公开站点配置（登录页/门户用） | 公开 |
| POST | `/api/system/upload-photo` | 通用图片上传 | 登录 |
| GET | `/api/users` | 用户分页列表 | admin |
| POST | `/api/users` | 创建用户 | admin |
| PUT | `/api/users/{uid}` | 更新用户（姓名/角色/密码） | admin |
| DELETE | `/api/users/{uid}` | 删除用户（不能删自己） | admin |

**GET /api/system/logs** 查询参数：`page`（默认 1）、`page_size`（默认 20）。响应 `items` 元素：`{ id, username, action, detail, ip, created_at }`。

**内置配置键**（`config_key`）：`code_rule`（编号规则）、`process_categories`（工序分类）、`status_flow`（状态流转）、`standard`（著录标准 WH/T 99—2023）、`rag_topk`（检索条数）。

**GET /api/system/public-config** 仅返回 `site_title`、`site_subtitle` 两个公开键。

**PUT /api/system/configs** 请求体：`{ "config_key": "...", "config_value": "...", "description": "..." }`。

### POST /api/system/upload-photo（重点接口）

通用图片上传（传承人照片 / 工序示意图 / 纹样图等），`multipart/form-data`：`file`（必填）+ `prefix`（文件名前缀，默认 `photo`，自动过滤非法字符）。

- 扩展名白名单：`.jpg .jpeg .png .webp .gif`；
- 图片魔数校验（防伪装扩展名），大小上限 **5MB**；
- 不写数据库，仅落盘到 `uploads/` 目录并写操作日志；
- 响应 `data`：`{ "filename": "photo_1730000000_a1b2c3.png", "url": "/uploads/photo_xxx.png", "size": 10240 }`，`url` 可直接填入 `photo_url` / `image_url` 字段。

**用户管理请求体**：

- 创建：`{ "username": "zhang", "password": "...", "real_name": "张三", "role": "editor" }`（role 必须为 admin/editor/viewer，用户名不可重复）；
- 更新：`{ "real_name": "...", "role": "...", "password": "..." }`（均可选）。

---

## 10. 根路由

| 方法 | 路径 | 说明 | 权限 |
|---|---|---|---|
| GET | `/` | 服务健康检查 / Index | 公开 |

---

## 附：接口统计

| 模块 | 接口数 |
|---|---:|
| 认证 /auth | 3 |
| 工序 /processes | 7 |
| 针法 /needles | 6 |
| 纹样 /patterns | 6 |
| 传承人 /inheritors | 6 |
| 多媒体 /media | 10 |
| 统计 /stats | 6 |
| 智能问答 /qa | 7 |
| 系统管理 /system | 5 |
| 用户管理 /users | 4 |
| 根路由 / | 1 |
| **合计** | **61** |
