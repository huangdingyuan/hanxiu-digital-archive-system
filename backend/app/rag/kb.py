"""RAG 知识库：基于 LangChain 的分块索引与混合检索管线

链路：Chroma 稠密检索 + BM25 稀疏检索（BM25Retriever）
      → EnsembleRetriever（RRF 融合）
      → 交叉编码器 Rerank 精排 + 语义冗余剔除（自定义 BaseRetriever）
      → 枚举型问题聚合块兜底

对外接口保持 load/status/rebuild/retrieve 不变，路由层无需改动。
"""
import logging
from pathlib import Path

import numpy as np
from langchain_chroma import Chroma
from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.retrievers import BaseRetriever

from ..config import settings
from ..database import SessionLocal
from ..models import CraftProcess, NeedleTechnique, Pattern, Inheritor, MediaResource, KbChunk, OralTranscript
from . import embedding
from .embedding import char_ngrams

logger = logging.getLogger(__name__)

KB_DIR = Path(__file__).resolve().parent / "kb_store" / "chroma"
COLLECTION = "hanxiu_kb"
# 聚合摘要块编号（枚举型问题兜底用）
ALL_CODES = ["HX-GX-ALL", "HX-ZF-ALL", "HX-WY-ALL", "HX-CR-ALL"]

_vectorstore: Chroma | None = None
_bm25: BM25Retriever | None = None
_bm25_docs: list[Document] = []


# —— LangChain 嵌入适配层：复用本地 BGE / legacy TF-IDF 编码器 ——
class LocalEmbeddings(Embeddings):
    """把 app.rag.embedding 封装成 LangChain Embeddings 接口"""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return embedding.encode(list(texts)).tolist()

    def embed_query(self, text: str) -> list[float]:
        return embedding.encode_query(text).tolist()


def _get_store() -> Chroma:
    """惰性获取 LangChain Chroma 向量库（持久化到磁盘，余弦相似度空间）"""
    global _vectorstore
    if _vectorstore is None:
        KB_DIR.mkdir(parents=True, exist_ok=True)
        _vectorstore = Chroma(
            collection_name=COLLECTION,
            embedding_function=LocalEmbeddings(),
            persist_directory=str(KB_DIR),
            collection_metadata={"hnsw:space": "cosine"},  # distance = 1 - cos_sim
        )
    return _vectorstore


def _tokenize(text: str) -> list[str]:
    """BM25 分词：中文单字 + 2/3 字组（与稠密检索保持同一粒度）"""
    return list(char_ngrams(text).keys())


# —— 自定义检索器：Rerank 精排 + 语义冗余剔除 ——
class RerankMMRRetriever(BaseRetriever):
    """在混合检索结果上做交叉编码器重排，并按余弦相似度剔除近重复片段"""

    base: BaseRetriever
    top_k: int = 8
    redundancy: float = 0.88  # 与已选片段相似度超过该阈值视为冗余

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun
    ) -> list[Document]:
        docs = [d for d in self.base.invoke(query) if d.page_content.strip()]
        if not docs:
            return []

        # 交叉编码器精排（替代 RRF 名次排序）
        scores = embedding.rerank(query, [d.page_content for d in docs])
        if scores is not None:
            pairs = sorted(zip(docs, scores), key=lambda p: p[1], reverse=True)
            ordered = [d for d, _ in pairs]
            rel = [float(s) for _, s in pairs]
            reranked = True
        else:
            ordered = docs
            # 无重排模型时按 RRF 名次映射到 0.55~0.95 区间
            n = max(len(docs) - 1, 1)
            rel = [0.95 - 0.40 * i / n for i in range(len(docs))]
            reranked = False

        # 语义冗余剔除（MMR 思想）：向量在编码侧已 L2 归一化，点积即余弦相似度
        vecs = embedding.encode([d.page_content for d in ordered]) if len(ordered) > 1 else None
        dense_sims = None
        if vecs is not None:
            qv = embedding.encode([query])[0]
            dense_sims = [float(np.dot(qv, v)) for v in vecs]
        picked: list[Document] = []
        picked_vecs: list[np.ndarray] = []
        for i, doc in enumerate(ordered):
            if len(picked) >= self.top_k:
                break
            if vecs is not None and picked_vecs:
                v = vecs[i]
                if any(float(np.dot(v, sv)) > self.redundancy for sv in picked_vecs):
                    continue
                picked_vecs.append(v)
            elif vecs is not None:
                picked_vecs.append(vecs[i])
            doc.metadata["score"] = round(rel[i], 4)
            doc.metadata["reranked"] = reranked
            if dense_sims is not None:
                doc.metadata["dense_sim"] = round(dense_sims[i], 4)
            picked.append(doc)
        return picked


def _build_sparse(docs: list[Document] | None = None) -> None:
    """构建 BM25 稀疏索引（启动/重建时调用）"""
    global _bm25, _bm25_docs
    if docs is None:
        data = _get_store().get(include=["documents", "metadatas"])
        docs = [
            Document(page_content=t or "", metadata=m or {})
            for t, m in zip(data.get("documents") or [], data.get("metadatas") or [])
        ]
    _bm25_docs = [d for d in docs if d.page_content.strip()]
    _bm25 = (
        BM25Retriever.from_documents(_bm25_docs, preprocess_func=_tokenize, k=settings.RAG_TOP_K)
        if _bm25_docs else None
    )
    logger.info("BM25 稀疏索引已构建：%d 个分块", len(_bm25_docs))


def _build_retriever(pool: int, top_k: int) -> RerankMMRRetriever:
    """组装 LangChain 检索链：稠密 + 稀疏（各取 pool 条）→ RRF → Rerank/去冗余 → top_k"""
    store = _get_store()
    dense = store.as_retriever(search_kwargs={"k": pool})
    if _bm25 is None:
        _build_sparse()
    if _bm25 is None:
        return RerankMMRRetriever(base=dense, top_k=top_k)
    _bm25.k = pool
    ensemble = EnsembleRetriever(retrievers=[dense, _bm25], weights=[0.5, 0.5], c=60)
    return RerankMMRRetriever(base=ensemble, top_k=top_k)


def _chunks_from_records(db) -> list[dict]:
    """从已校验档案提取字段级分块（300-500 字以内一块）"""
    chunks: list[dict] = []

    def add(source_type, source_id, code, name, field, text):
        text = (text or "").strip()
        if not text:
            return
        if len(text) > 500:
            for i in range(0, len(text), 480):
                chunks.append({
                    "source_type": source_type, "source_id": source_id,
                    "source_code": code, "source_name": name,
                    "field_name": field, "content": text[i:i + 480],
                })
        else:
            chunks.append({
                "source_type": source_type, "source_id": source_id,
                "source_code": code, "source_name": name,
                "field_name": field, "content": text,
            })

    for p in db.query(CraftProcess).filter(CraftProcess.status == 2).all():
        base = f"{p.name}（{p.code}，分类：{p.category}，累计工时约{p.est_hours}小时）"
        add("process", p.id, p.code, p.name, "概述", f"汉绣工序档案：{base}。{p.description}")
        add("process", p.id, p.code, p.name, "使用工具与材料",
            f"{p.name}使用的工具与材料：{p.tools_materials}")
        add("process", p.id, p.code, p.name, "操作要领",
            f"{p.name}的操作要领：{p.operation_points}")
        add("process", p.id, p.code, p.name, "注意事项",
            f"{p.name}的注意事项：{p.notes}")
    for n in db.query(NeedleTechnique).filter(NeedleTechnique.status == 2).all():
        add("needle", n.id, n.code, n.name, "针法描述",
            f"汉绣针法档案：{n.name}（{n.code}，类型：{n.type}，难度{n.difficulty}级）。{n.stitch_desc}")
    for pt in db.query(Pattern).filter(Pattern.status == 2).all():
        add("pattern", pt.id, pt.code, pt.name, "纹样著录",
            f"汉绣纹样档案：{pt.name}（{pt.code}，题材：{pt.motif}，时代：{pt.era}，"
            f"尺寸：{pt.size_spec}，色彩：{pt.color_scheme}）")
    for it in db.query(Inheritor).all():
        add("inheritor", it.id, it.code or "", it.name, "传承人简介",
            f"汉绣传承人档案：{it.name}（{it.code or ''}，谱系：{it.lineage}，称号：{it.title}）。{it.bio}")
    # ★ 口述转录分句优先入向量库（带时间戳，支撑 RAG 引用原话）
    transcripts = (db.query(OralTranscript, MediaResource)
                     .join(MediaResource, MediaResource.id == OralTranscript.media_id)
                     .filter(MediaResource.deleted == 0)
                     .order_by(OralTranscript.media_id, OralTranscript.start_sec).all())
    for t, m in transcripts:
        txt = (t.text or "").strip()
        if not txt:
            continue
        mm = int(t.start_sec // 60); ss = int(t.start_sec % 60)
        add("oral_transcript", m.id, m.code or "", m.title,
            f"口述分句 [{mm:02d}:{ss:02d}]", txt)
    # 兜底：没分句时才用大段 oral_text
    oral_without_transcript = (db.query(MediaResource)
                                  .filter(MediaResource.media_type == "oral",
                                          MediaResource.deleted == 0)
                                  .filter(~MediaResource.id.in_(
                                      db.query(OralTranscript.media_id).distinct()
                                  )))
    for m in oral_without_transcript.all():
        add("oral", m.id, m.code or "", m.title, "口述记录",
            f"口述访谈记录《{m.title}》：{m.oral_text}")

    # ★ 聚合摘要块：支撑「共有多少道工序 / 有哪些针法」等枚举型问题的全量召回
    procs = db.query(CraftProcess).filter(CraftProcess.status == 2).order_by(CraftProcess.seq_order).all()
    if procs:
        lst = "、".join(f"{p.name}（{p.code}，约{p.est_hours:g}小时）" for p in procs)
        add("aggregate", 0, "HX-GX-ALL", "工序全量汇总", "汇总清单",
            f"汉绣工序档案全量汇总：共 {len(procs)} 道已校验工序，按流程顺序为：{lst}。")
    needles = db.query(NeedleTechnique).filter(NeedleTechnique.status == 2).order_by(NeedleTechnique.code).all()
    if needles:
        lst = "、".join(f"{n.name}（{n.code}，{n.type}）" for n in needles)
        add("aggregate", 0, "HX-ZF-ALL", "针法全量汇总", "汇总清单",
            f"汉绣针法档案全量汇总：共 {len(needles)} 种已校验针法，分别是：{lst}。")
    from collections import Counter
    pats = db.query(Pattern).filter(Pattern.status == 2).all()
    if pats:
        motif_cnt = Counter(p.motif for p in pats if p.motif)
        parts = "、".join(f"{k} {v} 条" for k, v in motif_cnt.most_common())
        add("aggregate", 0, "HX-WY-ALL", "纹样全量汇总", "汇总清单",
            f"汉绣纹样档案全量汇总：共 {len(pats)} 条已校验纹样，题材母题 {len(motif_cnt)} 类：{parts}。")
    inhs = db.query(Inheritor).all()
    if inhs:
        lst = "、".join(f"{i.name}（{i.code or ''}，{i.title}）" for i in inhs)
        add("aggregate", 0, "HX-CR-ALL", "传承人全量汇总", "汇总清单",
            f"汉绣传承人档案全量汇总：共 {len(inhs)} 位传承人，分别是：{lst}。")
    return chunks


def rebuild() -> dict:
    """重建知识库：SQL 分块表 + Chroma 向量集合 + BM25 索引全量刷新"""
    global _vectorstore
    db = SessionLocal()
    try:
        chunks = _chunks_from_records(db)
        embedding.ensure_loaded()  # 触发 BGE 惰性加载，确定最终向量维度

        db.query(KbChunk).delete()
        ids: list[str] = []
        docs: list[Document] = []
        for c in chunks:
            row = KbChunk(**c)
            db.add(row)
            db.flush()
            ids.append(str(row.id))
            docs.append(Document(
                page_content=c["content"],
                metadata={
                    "chunk_id": str(row.id),
                    "source_type": c["source_type"], "source_id": c["source_id"],
                    "source_code": c["source_code"], "source_name": c["source_name"],
                    "field_name": c["field_name"],
                },
            ))
        db.commit()

        # 删旧建新：保证向量维度与当前编码器一致
        store = _get_store()
        try:
            store.delete_collection()
        except Exception:  # noqa: BLE001 首次构建时集合可能不存在
            pass
        _vectorstore = None
        store = _get_store()

        # 分批写入，避免超大批量内存/请求超限
        BATCH = 256
        for i in range(0, len(docs), BATCH):
            store.add_documents(docs[i:i + BATCH], ids=ids[i:i + BATCH])

        logger.info(
            "知识库重建完成：%d 个分块（dim=%d，embed_backend=%s，engine=langchain chroma+bm25）",
            len(chunks), embedding.dim(), embedding.backend_name(),
        )
        _build_sparse(docs)
        return {"chunks": len(chunks), "engine": "langchain(chroma+bm25+rrf+rerank)"}
    finally:
        db.close()


def load() -> None:
    """启动时加载 Chroma 持久化集合，并构建 BM25 稀疏索引"""
    try:
        store = _get_store()
        n = store._collection.count()
        logger.info("知识库已加载（LangChain Chroma）：%d 个分块", n)
        if n > 0:
            _build_sparse()
    except Exception as e:  # noqa: BLE001
        logger.warning("Chroma 知识库加载失败：%s", e)


def status() -> dict:
    try:
        chunks = _get_store()._collection.count()
    except Exception:  # noqa: BLE001
        chunks = 0
    return {
        "chunks": chunks,
        "vector_dim": embedding.dim(),
        "embed_backend": embedding.backend_name(),
        "engine": "langchain(chroma+bm25+rrf+rerank)",
        "rerank_model": embedding.RERANK_MODEL_NAME,
        "top_k": settings.RAG_TOP_K,
    }


def _aggregate_fallback(query: str, k: int, results: list[dict]) -> list[dict]:
    """枚举型问题兜底：「有哪些/多少道/列举」等问法未命中聚合块时，注入最相关的汇总块"""
    ENUM_HINTS = ("哪些", "多少种", "多少道", "多少位", "多少条", "列举", "一共", "都有什么", "有哪几")
    if not results or any(str(r.get("source_code", "")).endswith("-ALL") for r in results):
        return results
    if not any(h in query for h in ENUM_HINTS):
        return results
    pairs = _get_store().similarity_search_with_score(
        query, k=len(ALL_CODES), filter={"source_code": {"$in": ALL_CODES}},
    )
    if not pairs:
        return results
    doc, dist = min(pairs, key=lambda p: p[1])
    best_sim = round(1.0 - float(dist), 4)  # 余弦距离转相似度
    if best_sim <= 0.5:
        return results
    item = dict(doc.metadata)
    item["content"] = doc.page_content
    item["score"] = round(max(0.95, best_sim), 4)  # 兜底注入的汇总块按最高名次展示
    item["dense_sim"] = best_sim
    return [item] + results[:k - 1]


def retrieve(query: str, top_k: int | None = None) -> list[dict]:
    """LangChain 混合检索：Chroma 稠密 + BM25 稀疏（RRF 融合）→ Rerank 精排 → 去冗余"""
    try:
        n = _get_store()._collection.count()
    except Exception as e:  # noqa: BLE001
        logger.warning("知识库不可用：%s", e)
        return []
    if n == 0:
        return []
    k = min(top_k or settings.RAG_TOP_K, n)
    # 候选池扩大，供冗余剔除后补位
    pool = min(max(k * 4, 20), n)

    docs = _build_retriever(pool, k).invoke(query)
    results = []
    for d in docs:
        item = {kk: vv for kk, vv in d.metadata.items() if kk != "chunk_id"}
        item["content"] = d.page_content
        item["score"] = float(d.metadata.get("score", 0.0))
        results.append(item)
    # 语义相关度门限：优先用重排分数判定；无重排模型时退回稠密相似度
    # 全部低于门限视为无依据，由问答层明确拒答
    if results and all(r.get("reranked") for r in results):
        results = [r for r in results if r["score"] >= settings.RAG_MIN_SCORE]
    else:
        results = [r for r in results
                   if r.get("dense_sim") is None or r["dense_sim"] >= settings.RAG_MIN_SIM]
    return _aggregate_fallback(query, k, results)
