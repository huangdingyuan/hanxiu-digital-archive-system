"""智能问答接口：会话管理 / SSE 流式问答 / 知识库重建"""
import json
import logging
import re
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import ChatSession, ChatMessage, User
from ..response import ok
from ..schemas import SessionCreate
from ..security import get_current_user, require_role
from ..rag import kb, llm

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/qa", tags=["qa"])


@router.get("/kb/status")
def kb_status(db: Session = Depends(get_db)):
    return ok(kb.status())


@router.post("/kb/rebuild")
def kb_rebuild(user: User = Depends(require_role("admin", "editor"))):
    result = kb.rebuild()
    return ok(result, message="知识库重建完成")


@router.get("/sessions")
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (db.query(ChatSession).filter(ChatSession.user_id == user.id)
            .order_by(ChatSession.updated_at.desc()).all())
    return ok([{"id": s.id, "title": s.title, "updated_at": str(s.updated_at or "")}
               for s in rows])


@router.post("/sessions")
def create_session(body: SessionCreate, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    s = ChatSession(user_id=user.id, title=body.title or "新会话")
    db.add(s)
    db.commit()
    return ok({"id": s.id, "title": s.title}, message="会话已创建")


@router.delete("/sessions/{sid}")
def delete_session(sid: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    s = db.query(ChatSession).filter(ChatSession.id == sid, ChatSession.user_id == user.id).first()
    if not s:
        raise HTTPException(404, "会话不存在")
    db.query(ChatMessage).filter(ChatMessage.session_id == sid).delete()
    db.delete(s)
    db.commit()
    return ok(message="会话已删除")


@router.post("/sessions/batch-delete")
def batch_delete_sessions(payload: dict, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    """批量删除当前用户的历史会话（越权 ID 自动忽略）"""
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise HTTPException(400, "ids 必须为整数数组")
    rows = db.query(ChatSession).filter(
        ChatSession.user_id == user.id, ChatSession.id.in_(ids)).all()
    if rows:
        sids = [r.id for r in rows]
        db.query(ChatMessage).filter(ChatMessage.session_id.in_(sids)).delete(
            synchronize_session=False)
        for r in rows:
            db.delete(r)
        db.commit()
    return ok({"deleted": len(rows)}, message=f"已删除 {len(rows)} 个会话")


@router.get("/sessions/{sid}/messages")
def get_messages(sid: int, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    s = db.query(ChatSession).filter(ChatSession.id == sid, ChatSession.user_id == user.id).first()
    if not s:
        raise HTTPException(404, "会话不存在")
    rows = (db.query(ChatMessage).filter(ChatMessage.session_id == sid)
            .order_by(ChatMessage.id).all())
    return ok([{
        "id": m.id, "role": m.role, "content": m.content,
        "citations": json.loads(m.citations) if m.citations else [],
        "created_at": str(m.created_at or ""),
    } for m in rows])


@router.post("/ask")
async def ask(
    body: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """SSE 流式问答：事件 answer / done / error"""
    question = (body.get("question") or "").strip()
    session_id = body.get("session_id")
    if not question:
        raise HTTPException(400, "问题不能为空")
    if not session_id:
        s = ChatSession(user_id=user.id, title=question[:30])
        db.add(s)
        db.flush()
        session_id = s.id
    else:
        s = db.query(ChatSession).filter(
            ChatSession.id == session_id, ChatSession.user_id == user.id).first()
        if not s:
            raise HTTPException(404, "会话不存在")
    db.add(ChatMessage(session_id=session_id, role="user", content=question))
    db.commit()

    # 多轮记忆：取当前会话最近历史（排除刚插入的本轮提问），最多 4 轮传给模型
    hist_rows = (db.query(ChatMessage)
                 .filter(ChatMessage.session_id == session_id)
                 .order_by(ChatMessage.id.desc())
                 .offset(1).limit(8).all())
    history = [{"role": m.role, "content": m.content} for m in reversed(hist_rows)]

    # 会话自动命名：标题仍是默认值（新会话 / 会话 N）时，回答结束后按该会话第一条提问生成标题
    needs_title = bool(re.match(r"^(新会话|会话 \d+)$", s.title or ""))
    first_user_msg = (db.query(ChatMessage)
                      .filter(ChatMessage.session_id == session_id, ChatMessage.role == "user")
                      .order_by(ChatMessage.id.asc()).first())
    title_source = first_user_msg.content if first_user_msg else question

    # ② 查询改写/增强：仅多轮会话需要（首轮无历史、无指代，直接用原问题，省一次 LLM 调用）
    retrieve_query = question
    if history:
        try:
            retrieve_query = (await llm.rewrite_query(question, history)) or question
        except Exception:  # noqa: BLE001
            retrieve_query = question

    # ③ 查询向量化 → ④ 多路召回（稠密向量 + BM25 关键词，RRF 融合）→ ⑤ 重排
    hits = kb.retrieve(retrieve_query)

    # 检索无依据：直接明确拒答，避免大模型脱离档案编造
    if not hits:
        refusal = ("抱歉，现有汉绣档案知识库中没有检索到与该问题相关的可靠依据，无法给出有出处的回答。"
                   "建议换一种问法，或先在工序 / 针法 / 纹样档案中补充相关著录信息。")

        async def refusal_stream():
            yield f"data: {json.dumps({'event': 'session', 'session_id': session_id}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'event': 'citations', 'citations': []}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'event': 'answer', 'delta': refusal}, ensure_ascii=False)}\n\n"
            db.add(ChatMessage(session_id=session_id, role="assistant",
                               content=refusal, citations="[]"))
            s.updated_at = datetime.now()
            if needs_title:
                s.title = title_source[:20]
            db.commit()
            if needs_title:
                yield f"data: {json.dumps({'event': 'title', 'title': s.title}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'event': 'done'}, ensure_ascii=False)}\n\n"

        return StreamingResponse(refusal_stream(), media_type="text/event-stream")

    context = "\n\n".join(
        f"片段{i + 1}（{h['source_code']} {h['source_name']}/{h['field_name']}，"
        f"相关度{round(h['score'] * 100)}%）：{h['content']}"
        for i, h in enumerate(hits)
    )
    citations = [{
        "source_code": h["source_code"], "source_name": h["source_name"],
        "field_name": h["field_name"],
        "relevance": round(h["score"] * 100, 1),
        "excerpt": h["content"][:120],
    } for h in hits]

    async def event_stream():
        full = []
        yield f"data: {json.dumps({'event': 'session', 'session_id': session_id}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'event': 'citations', 'citations': citations}, ensure_ascii=False)}\n\n"
        reasoning_started = None
        content_started = False
        try:
            async for chunk in llm.stream_answer(question, context, history=history):
                if chunk["type"] == "reasoning":
                    # 推理模型思维链：下发增量供前端折叠展示
                    if reasoning_started is None:
                        reasoning_started = time.time()
                    yield f"data: {json.dumps({'event': 'thinking', 'delta': chunk['text']}, ensure_ascii=False)}\n\n"
                else:
                    if not content_started:
                        content_started = True
                        secs = round(time.time() - reasoning_started, 1) if reasoning_started else 0
                        yield f"data: {json.dumps({'event': 'thinking_done', 'seconds': secs}, ensure_ascii=False)}\n\n"
                    full.append(chunk["text"])
                    yield f"data: {json.dumps({'event': 'answer', 'delta': chunk['text']}, ensure_ascii=False)}\n\n"
        except Exception as e:  # noqa: BLE001
            yield f"data: {json.dumps({'event': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"
        answer = "".join(full)
        db.add(ChatMessage(
            session_id=session_id, role="assistant",
            content=answer or "（未获取到答案）",
            citations=json.dumps(citations, ensure_ascii=False),
        ))
        s.updated_at = datetime.now()
        db.commit()
        # 标题仍是默认值：按会话第一条提问生成标题并下发（失败则兜底用其前 20 字）
        if needs_title:
            try:
                title = await llm.gen_title(title_source)
            except Exception as e:  # noqa: BLE001
                logger.warning("会话标题生成失败，回退截取提问：%s", e)
                title = title_source[:20]
            if title:
                s.title = title
                db.commit()
                yield f"data: {json.dumps({'event': 'title', 'title': title}, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps({'event': 'done'}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
