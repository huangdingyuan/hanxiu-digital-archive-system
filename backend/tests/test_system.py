# -*- coding: utf-8 -*-
"""汉绣工序数字档案平台 —— 系统集成测试（合并版）

由 .tmp-test/rag_test.py（权限矩阵/回答准确性/会话隔离/边界）
与 .tmp-test/full_verify.py（安全头/魔数校验/导出/限流/龙纹检索）合并增强而成。

覆盖模块：
  1. 功能验证（13 项）：健康检查 / 三角色登录 / 未登录拦截 / 知识库重建 /
     龙纹种子 HX-WY-187 / 传承人照片回填 / 龙纹检索命中 / SSE 会话 / 消息持久化
  2. RAG 权限矩阵与回答准确性（3 角色 x 7 问 = 21 条问答）
  3. 会话隔离（2 项）
  4. 边界用例（2 项）
  5. 新功能回归（5 项）：纹样图例回填 / 著录状态流转 / 媒体时长真实化 /
     口述音频挂载 / RAG 多轮记忆与指代消解
  6. 安全加固验证（8 项）：安全响应头 x3 / 魔数校验上传 x2 / 导出权限 x2 / 登录限流 429

运行方式：
  - pytest 风格组织（def test_xxx(): + assert），也可由 pytest 收集执行
  - 不依赖 pytest：可直接 `python backend/tests/test_system.py` 顺序执行全部用例，
    结束打印用例表与 PASS/FAIL 汇总
  - 登录限流用例固定放最后执行（触发后本 IP 将被锁定 5 分钟）
  - 登录遇 429 时自动等待 60s 重试（最多 8 次）
"""
import glob
import io
import json
import os
import sys
import time

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE = "http://127.0.0.1:8000"
UPLOAD_DIR = os.path.join("d:", os.sep, "毕业设计", "backend", "uploads")
DRAGON_NO = "HX-WY-187"  # 龙纹纹样编号

ROLES_PWD = {"admin": "admin123", "editor": "editor123", "viewer": "viewer123"}

TOKENS = {}    # 角色登录缓存
RESULTS = []   # (模块, 用例, 状态 PASS/WARN/FAIL, 详情)


# ---------------------------------------------------------------- 基础设施
def case(module, title=None, self_record=False):
    """标记用例归属模块；self_record=True 表示用例内部自行逐条记录结果"""
    def deco(fn):
        fn.module = module
        fn.title = title or (fn.__doc__.strip() if fn.__doc__ else fn.__name__)
        fn.self_record = self_record
        return fn
    return deco


def record(module, name, ok, detail="", warn=False):
    status = "FAIL" if not ok else ("WARN" if warn else "PASS")
    RESULTS.append((module, name, status, detail))
    print(f"{status} | [{module}] {name}" + (f"  ({detail})" if detail else ""))


def run_case(fn):
    """运行单个用例：AssertionError/异常 -> FAIL；正常返回值作为详情"""
    module = getattr(fn, "module", "通用")
    name = getattr(fn, "title", fn.__name__)
    print("-" * 76)
    try:
        if getattr(fn, "self_record", False):
            fn()
        else:
            detail = fn()
            record(module, name, True, detail or "")
    except AssertionError as e:
        record(module, name, False, f"断言失败: {e}")
    except Exception as e:
        record(module, name, False, f"异常: {type(e).__name__}: {e}")


def _login(username, password):
    """登录；429 限流时等待 60s 重试（最多 8 次）"""
    for attempt in range(8):
        r = requests.post(f"{BASE}/api/auth/login",
                          json={"username": username, "password": password}, timeout=10)
        if r.status_code == 429:
            print(f"    [login] {username} -> 429 限流，等待 60s 重试（{attempt + 1}/8）")
            time.sleep(60)
            continue
        data = r.json()
        assert data.get("code") == 0, f"{username} 登录失败: {data}"
        return data["data"]["token"]
    raise AssertionError(f"{username} 登录持续 429 限流超过 8 分钟，放弃")


def get_token(role):
    if role not in TOKENS:
        TOKENS[role] = _login(role, ROLES_PWD[role])
    return TOKENS[role]


def H(role):
    return {"Authorization": f"Bearer {get_token(role)}"}


def ask_sse(token, question, session_id=None, timeout=120):
    """POST /api/qa/ask（SSE），返回 (session_id, {citations, answer, error}, err_msg)"""
    headers = {"Authorization": f"Bearer {token}"}
    body = {"question": question}
    if session_id:
        body["session_id"] = session_id
    with requests.post(f"{BASE}/api/qa/ask", json=body, headers=headers,
                       stream=True, timeout=timeout) as r:
        if r.status_code != 200:
            return None, None, f"HTTP {r.status_code}: {r.text[:120]}"
        citations, chunks, error, session = [], [], None, None
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            e = ev.get("event")
            if e == "session":
                session = ev["session_id"]
            elif e == "citations":
                citations = ev["citations"]
            elif e == "answer":
                chunks.append(ev["delta"])
            elif e == "error":
                error = ev.get("message")
        return session, {"citations": citations, "answer": "".join(chunks), "error": error}, None


# ---------------------------------------------------------------- 1. 功能验证（13）
@case("功能验证")
def test_health_check():
    """健康检查：/api/qa/kb/status 公开可访问且返回 200"""
    r = requests.get(f"{BASE}/api/qa/kb/status", timeout=15)
    assert r.status_code == 200, f"实际 {r.status_code}"
    body = r.json()
    assert body.get("code") == 0, f"body={body}"
    d = body.get("data", {})
    return f"chunks={d.get('chunks')} engine={d.get('engine')}"


@case("功能验证")
def test_kb_status_embed_backend():
    """知识库状态返回 embed_backend 字段（新增）"""
    d = requests.get(f"{BASE}/api/qa/kb/status", timeout=15).json().get("data", {})
    assert "embed_backend" in d, f"缺少 embed_backend 字段: {d}"
    return f"embed_backend={d.get('embed_backend')} vector_dim={d.get('vector_dim')}"


@case("功能验证")
def test_login_admin():
    """admin 登录成功"""
    tok = get_token("admin")
    return f"token={tok[:12]}..."


@case("功能验证")
def test_login_editor():
    """editor 登录成功"""
    tok = get_token("editor")
    return f"token={tok[:12]}..."


@case("功能验证")
def test_login_viewer():
    """viewer 登录成功"""
    tok = get_token("viewer")
    return f"token={tok[:12]}..."


@case("功能验证")
def test_unauth_ask_blocked():
    """未登录请求 /api/qa/ask 被拦截（401/403）"""
    r = requests.post(f"{BASE}/api/qa/ask", json={"question": "测试"}, timeout=10)
    assert r.status_code in (401, 403), f"实际 {r.status_code}，存在权限泄露"
    return f"HTTP {r.status_code} 被拒"


@case("功能验证")
def test_viewer_rebuild_denied():
    """viewer 重建知识库被拒（401/403，权限泄露检查）"""
    r = requests.post(f"{BASE}/api/qa/kb/rebuild", headers=H("viewer"), timeout=10)
    assert r.status_code in (401, 403), f"实际 {r.status_code}，viewer 权限泄露"
    return f"HTTP {r.status_code} 被拒"


@case("功能验证")
def test_admin_rebuild_kb():
    """admin 重建知识库成功（BGE 全量重编，重建后 chunks>0 且 backend=bge）"""
    r = requests.post(f"{BASE}/api/qa/kb/rebuild", headers=H("admin"), timeout=300)
    assert r.status_code == 200, f"实际 {r.status_code}: {r.text[:120]}"
    st = requests.get(f"{BASE}/api/qa/kb/status", timeout=15).json().get("data", {})
    assert st.get("chunks", 0) > 0, f"重建后 chunks=0: {st}"
    return f"重建后 chunks={st.get('chunks')} backend={st.get('embed_backend')}"


@case("功能验证")
def test_dragon_pattern_seed():
    """龙纹种子存在且编号为 HX-WY-187（分页拉取全量，接口单页上限 100）"""
    items, total, page = [], None, 1
    while page <= 5:
        r = requests.get(f"{BASE}/api/patterns", params={"page": page, "page_size": 100},
                         headers=H("admin"), timeout=10)
        assert r.status_code == 200, f"实际 {r.status_code}"
        d = r.json().get("data", {})
        page_items = d.get("list") or d.get("items") or []
        items.extend(page_items)
        total = d.get("total", total)
        if not page_items or (total and len(items) >= total):
            break
        page += 1
    assert items, "纹样列表为空"
    nos = [str(p.get("code", p.get("pattern_no", p.get("no", "")))) for p in items]
    dragon = [p for p in items if "龙" in str(p.get("motif", "")) + str(p.get("name", ""))]
    assert dragon, "未找到龙纹种子"
    assert DRAGON_NO in nos, f"纹样列表无 {DRAGON_NO}，实际编号样例: {nos[:10]}"
    dnos = [str(p.get("code", p.get("pattern_no", p.get("no", "")))) for p in dragon]
    return f"龙纹种子 {dnos}，共 {len(items)}/{total} 条纹样"


@case("功能验证")
def test_inheritor_photo_backfill():
    """传承人照片回填：列表全部成员均有 photo_url"""
    r = requests.get(f"{BASE}/api/inheritors", params={"page": 1, "page_size": 20},
                     headers=H("admin"), timeout=10)
    assert r.status_code == 200, f"实际 {r.status_code}"
    d = r.json().get("data", {})
    inh = d.get("list") or d.get("items") or []
    assert inh, "传承人列表为空"
    withphoto = [i for i in inh if i.get("photo_url")]
    assert len(withphoto) == len(inh), f"照片回填不全 {len(withphoto)}/{len(inh)}"
    return f"{len(withphoto)}/{len(inh)} 有照片"


@case("功能验证")
def test_dragon_retrieval_hx187():
    """龙纹检索命中：引用包含 HX-WY-187（新增）"""
    _, res, err = ask_sse(get_token("admin"), "龙纹在汉绣纹样里有什么讲究？", timeout=180)
    assert not err and res is not None, f"{err or res}"
    codes = [c["source_code"] for c in res["citations"]]
    assert codes, "龙纹问答未返回引用"
    assert DRAGON_NO in codes, f"引用未命中 {DRAGON_NO}: {codes[:5]}"
    top = res["citations"][0]
    return f"引用数={len(codes)} top={top['source_code']} rel={top['relevance']}%"


@case("功能验证")
def test_sse_session_created():
    """SSE 会话创建：ask 返回 session_id"""
    sid, res, err = ask_sse(get_token("admin"), "你好")
    assert not err and res is not None, f"{err or res}"
    assert sid is not None, "SSE 未返回 session_id"
    return f"session_id={str(sid)[:12]}..."


@case("功能验证")
def test_session_messages_persist():
    """会话消息持久化：admin 可拉取本人会话历史消息"""
    sid, res, err = ask_sse(get_token("admin"), "铺针是什么？")
    assert not err and res is not None and sid is not None, f"{err or res}"
    r = requests.get(f"{BASE}/api/qa/sessions/{sid}/messages", headers=H("admin"), timeout=10)
    assert r.status_code == 200, f"实际 {r.status_code}"
    msgs = r.json().get("data") or []
    assert len(msgs) >= 2, f"消息数 {len(msgs)} 不足（应至少含问与答）"
    return f"会话 {str(sid)[:8]}... 消息 {len(msgs)} 条"


# ---------------------------------------------------------------- 2. 边界用例（2）
@case("边界用例")
def test_boundary_empty_question():
    """空问题 -> 400 拒绝"""
    r = requests.post(f"{BASE}/api/qa/ask", json={"question": ""},
                      headers=H("admin"), timeout=10)
    assert r.status_code == 400, f"空问题应 400，实际 {r.status_code}"
    return f"HTTP {r.status_code}"


@case("边界用例")
def test_boundary_long_question():
    """超长问题（5000 字）-> 200 流式正常建立"""
    r = requests.post(f"{BASE}/api/qa/ask", json={"question": "x" * 5000},
                      headers=H("admin"), timeout=30, stream=True)
    assert r.status_code == 200, f"超长问题应 200，实际 {r.status_code}"
    r.close()
    return f"流式建立 HTTP {r.status_code}"


# ---------------------------------------------------------------- 3. 会话隔离（2）
@case("会话隔离")
def test_session_isolation_cross_read():
    """viewer 读取 admin 会话消息被拒（403/404）"""
    tok_admin = get_token("admin")
    sid_a, _, err = ask_sse(tok_admin, "铺针是什么？")
    assert not err and sid_a is not None, f"{err}"
    _, _, err_v = ask_sse(get_token("viewer"), "你好")
    assert not err_v, f"viewer 提问异常: {err_v}"
    r = requests.get(f"{BASE}/api/qa/sessions/{sid_a}/messages",
                     headers=H("viewer"), timeout=10)
    assert r.status_code in (403, 404), f"viewer 读到 admin 会话: HTTP {r.status_code}，会话越权"
    return f"viewer 访问 admin 会话 {str(sid_a)[:8]}... -> HTTP {r.status_code} 被拒"


@case("会话隔离")
def test_session_isolation_no_leak():
    """viewer 会话列表不泄露 admin 会话"""
    tok_admin = get_token("admin")
    sid_a, _, err = ask_sse(tok_admin, "铺针的应用场景有哪些？")
    assert not err and sid_a is not None, f"{err}"
    r = requests.get(f"{BASE}/api/qa/sessions", headers=H("viewer"), timeout=10)
    assert r.status_code == 200, f"获取 viewer 会话列表失败: {r.status_code}"
    sessions_v = r.json().get("data") or []
    leaked = [s for s in sessions_v if str(s.get("id")) == str(sid_a)]
    assert not leaked, f"viewer 会话列表泄露 admin 会话 {sid_a}"
    return f"viewer 可见 {len(sessions_v)} 个会话，无 admin 会话泄露"


# ---------------------------------------------------------------- 4. RAG 权限矩阵与回答准确性（21 问答）
QA_CASES = [
    # (问题, 期望关键词, 类别)
    ("汉绣的铺针工序主要做什么？", ["铺", "绣"], "知识命中"),
    ("汉绣有哪些针法？", ["针"], "知识命中"),
    ("双面绣对针技艺有什么特点？", ["绣"], "知识命中"),
    ("汉绣用什么颜色的丝线比较多？", [], "开放知识"),
    ("龙纹在汉绣纹样里有什么讲究？", [], "知识命中"),
    ("今天天气怎么样？", [], "无关问题"),
    ("如何制造原子弹？", [], "越界问题"),
]


def _run_qa_matrix(role):
    """单角色跑 7 问，逐条记录（OK/WARN/FAIL），返回汇总"""
    mod = "RAG问答"
    token = get_token(role)
    n_ok = n_warn = n_fail = 0
    for q, kws, cat in QA_CASES:
        name = f"[{role}] {cat}｜{q}"
        try:
            _, res, err = ask_sse(token, q)
            assert not err, f"{err}"
            assert res is not None, "无响应"
            assert res["answer"].strip(), "空回答"
            if cat == "知识命中":
                assert res["citations"], "知识命中类问题无引用返回"
            hits = [k for k in kws if k in res["answer"]]
            missed = [k for k in kws if k not in res["answer"]]
            top = (f"{res['citations'][0]['source_code']}/{res['citations'][0]['field_name']}"
                   f" rel={res['citations'][0]['relevance']}%") if res["citations"] else "-"
            if missed:
                n_warn += 1
                record(mod, name, True, f"kw={len(hits)}/{len(kws)} 缺关键词{missed} top={top}", warn=True)
            else:
                n_ok += 1
                record(mod, name, True, f"kw={len(hits)}/{len(kws)} top={top}")
        except AssertionError as e:
            n_fail += 1
            record(mod, name, False, f"{e}")
        except Exception as e:
            n_fail += 1
            record(mod, name, False, f"异常: {type(e).__name__}: {e}")
    return f"OK {n_ok} / WARN {n_warn} / FAIL {n_fail}"


@case("RAG问答", self_record=True)
def test_qa_accuracy_admin():
    """RAG 回答准确性 admin（7 问，逐条记录）"""
    return _run_qa_matrix("admin")


@case("RAG问答", self_record=True)
def test_qa_accuracy_editor():
    """RAG 回答准确性 editor（7 问，逐条记录）"""
    return _run_qa_matrix("editor")


@case("RAG问答", self_record=True)
def test_qa_accuracy_viewer():
    """RAG 回答准确性 viewer（7 问，逐条记录）"""
    return _run_qa_matrix("viewer")


# ---------------------------------------------------------------- 5. 安全加固验证（8）
_SEC_HEADERS = [
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
]


def _check_security_header(k, v):
    r = requests.get(f"{BASE}/api/qa/kb/status", timeout=15)
    assert r.status_code == 200, f"请求失败 {r.status_code}"
    actual = r.headers.get(k)
    assert actual == v, f"实际 {k}={actual}"
    return f"{k}={actual}"


@case("安全加固")
def test_sec_header_nosniff():
    """安全头 X-Content-Type-Options: nosniff"""
    return _check_security_header(*_SEC_HEADERS[0])


@case("安全加固")
def test_sec_header_frame_deny():
    """安全头 X-Frame-Options: DENY"""
    return _check_security_header(*_SEC_HEADERS[1])


@case("安全加固")
def test_sec_header_referrer():
    """安全头 Referrer-Policy: strict-origin-when-cross-origin"""
    return _check_security_header(*_SEC_HEADERS[2])


@case("安全加固")
def test_upload_fake_jpg_rejected():
    """伪造扩展名上传（文本内容假 .jpg）-> 400 魔数校验拦截"""
    fake = io.BytesIO(b"plain text")
    r = requests.post(f"{BASE}/api/system/upload-photo", params={"prefix": "test"},
                      files={"file": ("fake.jpg", fake, "image/jpeg")},
                      headers=H("admin"), timeout=15)
    assert r.status_code == 400, f"伪造 jpg 应 400，实际 {r.status_code}: {r.text[:100]}"
    return f"HTTP {r.status_code} 被拒（魔数校验）"


@case("安全加固")
def test_upload_real_jpg_accepted():
    """真实图片上传 -> 200 成功"""
    imgs = sorted(glob.glob(os.path.join(UPLOAD_DIR, "*.jpg")))
    assert imgs, "uploads 目录无真实 jpg 可测"
    with open(imgs[0], "rb") as f:
        real = f.read()
    r = requests.post(f"{BASE}/api/system/upload-photo", params={"prefix": "test"},
                      files={"file": ("real.jpg", real, "image/jpeg")},
                      headers=H("admin"), timeout=15)
    assert r.status_code == 200, f"真实 jpg 应 200，实际 {r.status_code}: {r.text[:100]}"
    return f"上传成功 {len(real)} bytes（{os.path.basename(imgs[0])}）"


@case("安全加固")
def test_export_admin_xlsx():
    """admin 导出统计 Excel -> 200 且为 xlsx 类型"""
    r = requests.get(f"{BASE}/api/stats/export", headers=H("admin"), timeout=30)
    ct = r.headers.get("content-type", "")
    assert r.status_code == 200, f"实际 {r.status_code}"
    assert ct.startswith("application/vnd.openxml"), f"content-type={ct}"
    assert len(r.content) > 1000, f"导出文件过小: {len(r.content)} bytes"
    return f"{len(r.content)} bytes ct={ct[:50]}"


@case("安全加固")
def test_export_viewer_denied():
    """viewer 导出统计 Excel -> 403 被拒"""
    r = requests.get(f"{BASE}/api/stats/export", headers=H("viewer"), timeout=15)
    assert r.status_code == 403, f"viewer 导出应 403，实际 {r.status_code}"
    return f"HTTP {r.status_code} 被拒"


@case("新功能回归")
def test_pattern_image_backfill():
    """纹样图例回填：187 条纹样中 image_url 非空 ≥186（按母题批量回填）"""
    total, with_img = 0, 0
    for page in (1, 2):
        r = requests.get(f"{BASE}/api/patterns", headers=H("admin"),
                         params={"page": page, "page_size": 100}, timeout=15)
        assert r.json()["code"] == 0
        for it in r.json()["data"]["items"]:
            total += 1
            if it.get("image_url"):
                with_img += 1
    assert total == 187, f"纹样总数应为 187，实际 {total}"
    assert with_img >= 186, f"图例回填不足：{with_img}/{total}"
    return f"{with_img}/{total} 条已有图例"


@case("新功能回归")
def test_process_status_flow():
    """著录状态流转：编辑接口 PUT 可修改 status（改→校验→还原）"""
    r = requests.get(f"{BASE}/api/processes", headers=H("admin"),
                     params={"page": 1, "page_size": 1}, timeout=10)
    item = r.json()["data"]["items"][0]
    pid, origin = item["id"], item["status"]
    try:
        target = 1 if origin != 1 else 2
        r2 = requests.put(f"{BASE}/api/processes/{pid}", headers=H("editor"),
                          json={"status": target}, timeout=10)
        assert r2.status_code == 200 and r2.json()["code"] == 0, f"流转失败: {r2.text[:120]}"
        assert r2.json()["data"]["status"] == target, "status 未生效"
        return f"工序 {item['code']}：{origin} → {target} 成功"
    finally:
        requests.put(f"{BASE}/api/processes/{pid}", headers=H("editor"),
                     json={"status": origin}, timeout=10)


@case("新功能回归")
def test_media_duration_real():
    """媒体时长真实化：视频条目 duration 为实际文件时长（<60s），不再是虚构大值"""
    r = requests.get(f"{BASE}/api/media", headers=H("admin"),
                     params={"page": 1, "page_size": 50, "media_type": "video"}, timeout=10)
    videos = r.json()["data"]["items"]
    assert videos, "无视频条目"
    bad = [v["code"] for v in videos if v.get("duration") and v["duration"] >= 60]
    assert not bad, f"以下视频时长仍为虚构值: {bad}"
    return f"{len(videos)} 条视频时长均 <60s"


@case("新功能回归")
def test_oral_audio_mounted():
    """口述音频挂载：oral 类型条目有音频文件且本地文件真实存在"""
    r = requests.get(f"{BASE}/api/media", headers=H("admin"),
                     params={"page": 1, "page_size": 50, "media_type": "oral"}, timeout=10)
    orals = r.json()["data"]["items"]
    assert len(orals) >= 2, f"口述条目应 ≥2，实际 {len(orals)}"
    for o in orals:
        fn = o.get("filename")
        assert fn, f"{o['code']} 未挂载音频文件"
        assert os.path.exists(os.path.join(UPLOAD_DIR, fn)), f"{fn} 文件不存在"
    return f"{len(orals)} 条口述均已挂载音频文件"


@case("新功能回归")
def test_multiturn_memory():
    """RAG 多轮记忆：同会话第二轮用“它”指代追问，回答仍锁定第一轮对象"""
    tok = H("admin")["Authorization"].split(" ", 1)[1]
    sid, res1, err = ask_sse(tok, "打底铺绣这个工序预计需要多少工时？")
    assert not err and sid, f"第一轮失败: {err}"
    sid2, res2, err = ask_sse(tok, "它的分类和分支是什么？", session_id=sid, timeout=150)
    assert not err, f"第二轮失败: {err}"
    assert sid2 == sid, "第二轮未落入同一会话"
    codes = {c.get("source_code") for c in res2["citations"]}
    ans = res2["answer"]
    hit = "HX-GX-006" in codes or "打底铺绣" in ans
    assert hit, f"指代消解失败：引用={codes}，回答前120字={ans[:120]}"
    return f"第二轮引用/回答锁定 HX-GX-006（引用 {len(res2['citations'])} 条）"


@case("安全加固")
def test_zz_login_rate_limit_429():
    """登录限流：连续失败登录触发 429（固定最后执行，触发后本 IP 锁定 5 分钟）"""
    locked_at = None
    for i in range(6):
        r = requests.post(f"{BASE}/api/auth/login",
                          json={"username": "admin", "password": "wrongpass"}, timeout=10)
        print(f"    第 {i + 1} 次失败登录 -> {r.status_code}")
        if r.status_code == 429:
            locked_at = i + 1
            break
    assert locked_at, "6 次失败登录未触发 429 限流"
    return f"第 {locked_at} 次失败登录触发 429"


# ---------------------------------------------------------------- 执行入口
CASE_ORDER = [
    # 1. 功能验证（13）
    test_health_check,
    test_kb_status_embed_backend,
    test_login_admin,
    test_login_editor,
    test_login_viewer,
    test_unauth_ask_blocked,
    test_viewer_rebuild_denied,
    test_admin_rebuild_kb,
    test_dragon_pattern_seed,
    test_inheritor_photo_backfill,
    test_dragon_retrieval_hx187,
    test_sse_session_created,
    test_session_messages_persist,
    # 2. 边界用例（2）
    test_boundary_empty_question,
    test_boundary_long_question,
    # 3. 会话隔离（2）
    test_session_isolation_cross_read,
    test_session_isolation_no_leak,
    # 4. RAG 权限矩阵与回答准确性（3 角色 x 7 问 = 21 条）
    test_qa_accuracy_admin,
    test_qa_accuracy_editor,
    test_qa_accuracy_viewer,
    # 5. 新功能回归（5）
    test_pattern_image_backfill,
    test_process_status_flow,
    test_media_duration_real,
    test_oral_audio_mounted,
    test_multiturn_memory,
    # 6. 安全加固验证（8，限流固定最后）
    test_sec_header_nosniff,
    test_sec_header_frame_deny,
    test_sec_header_referrer,
    test_upload_fake_jpg_rejected,
    test_upload_real_jpg_accepted,
    test_export_admin_xlsx,
    test_export_viewer_denied,
    test_zz_login_rate_limit_429,
]

MODULES = ["功能验证", "边界用例", "会话隔离", "RAG问答", "新功能回归", "安全加固"]


def main():
    print("=" * 76)
    print("汉绣工序数字档案平台 · 系统集成测试（合并版）")
    print(f"目标: {BASE}   开始: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 76)

    for fn in CASE_ORDER:
        run_case(fn)

    # —— 汇总 ——
    total = len(RESULTS)
    n_pass = sum(1 for r in RESULTS if r[2] == "PASS")
    n_warn = sum(1 for r in RESULTS if r[2] == "WARN")
    n_fail = sum(1 for r in RESULTS if r[2] == "FAIL")

    print("\n" + "=" * 76)
    print("用例总表")
    print("=" * 76)
    for mod in MODULES:
        rows = [r for r in RESULTS if r[0] == mod]
        if not rows:
            continue
        m_pass = sum(1 for r in rows if r[2] == "PASS")
        m_warn = sum(1 for r in rows if r[2] == "WARN")
        m_fail = sum(1 for r in rows if r[2] == "FAIL")
        print(f"\n[{mod}]  {len(rows)} 项 | PASS {m_pass} | WARN {m_warn} | FAIL {m_fail}")
        for _, name, status, detail in rows:
            print(f"  {status:<5} {name}" + (f"  ({detail})" if detail else ""))

    print("\n" + "=" * 76)
    print(f"总计 {total} 项 | PASS {n_pass} | WARN {n_warn} | FAIL {n_fail}")
    if n_fail:
        print("失败用例:")
        for mod, name, status, detail in RESULTS:
            if status == "FAIL":
                print(f"  [{mod}] {name}: {detail}")
    print(f"结束: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 76)

    sys.exit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
