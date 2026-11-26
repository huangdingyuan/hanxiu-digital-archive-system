"""向量化：默认本地 BGE 中文语义嵌入（BAAI/bge-small-zh-v1.5），不可用时回退字符 n-gram TF-IDF 哈希向量

通过配置 RAG_EMBED_BACKEND 切换：auto（默认，bge 依赖可用即用，否则回退 legacy）/ bge / legacy。
BGE 模型惰性加载：首次编码时才载入内存，避免拖慢应用启动。
"""
import hashlib
import logging
import math
import os
from collections import Counter

import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)

# 国内镜像兜底（显式设置过 HF_ENDPOINT 时不覆盖）；须在 huggingface 相关库导入前生效
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

_DIM = settings.EMBED_DIM
BGE_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
# BGE 官方检索指令：仅加在查询侧，文档侧不加
BGE_QUERY_INSTRUCTION = "为这个句子生成表示以用于检索相关文章："

_bge_model = None  # 惰性加载的 SentenceTransformer 实例
_bge_failed = False  # 首次加载失败标记，避免每次请求反复重试


def _hash_index(token: str) -> int:
    return int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % _DIM


def char_ngrams(text: str, ngram_range=(1, 3)) -> Counter:
    """对中文按单字 + 2/3 字组切分，英文按空格词"""
    counter: Counter = Counter()
    clean = "".join(text.split())
    for n in range(ngram_range[0], ngram_range[1] + 1):
        if len(clean) < n:
            if len(clean) > 0:
                counter[clean] += 1
            continue
        for i in range(len(clean) - n + 1):
            counter[clean[i:i + n]] += 1
    for word in text.split():
        if word.isascii():
            counter[word.lower()] += 1
    return counter


def _legacy_embed(text: str) -> np.ndarray:
    """旧版兜底：字符 n-gram TF-IDF 哈希向量（L2 归一化）"""
    counter = char_ngrams(text)
    if not counter:
        vec = np.zeros(_DIM, dtype="float32")
        vec[0] = 1.0
        return vec
    total = sum(counter.values())
    vec = np.zeros(_DIM, dtype="float32")
    for token, cnt in counter.items():
        # TF * log(1 + len(token) 权重)，常见子串降权
        vec[_hash_index(token)] += (cnt / total) * (1.0 + math.log(len(token)))
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec /= norm
    return vec


def _bge_enabled() -> bool:
    """按配置判断是否尝试使用 BGE（auto 时仅探测依赖是否可导入，不加载模型）"""
    backend = settings.RAG_EMBED_BACKEND.lower()
    if backend == "bge":
        return True
    if backend == "legacy":
        return False
    try:  # auto
        import sentence_transformers  # noqa: F401
        return True
    except ImportError:
        return False


def _model_dim(model) -> int:
    """获取模型输出维度（兼容 sentence-transformers 新旧版本 API）"""
    fn = getattr(model, "get_embedding_dimension", None) or model.get_sentence_embedding_dimension
    return int(fn())


def _load_bge():
    """惰性加载 BGE 模型；失败时 auto/未指定则回退 legacy，显式强制 bge 则抛错"""
    global _bge_model, _bge_failed
    if _bge_model is not None:
        return _bge_model
    if _bge_failed:
        return None
    try:
        from sentence_transformers import SentenceTransformer
        _bge_model = SentenceTransformer(BGE_MODEL_NAME)
        logger.info("BGE 嵌入模型已加载：%s（dim=%d）", BGE_MODEL_NAME, _model_dim(_bge_model))
        return _bge_model
    except Exception as e:
        if settings.RAG_EMBED_BACKEND.lower() == "bge":
            raise
        _bge_failed = True
        logger.warning("BGE 模型加载失败，回退 legacy TF-IDF 编码：%s", e)
        return None


def ensure_loaded() -> int:
    """确保当前后端就绪（触发惰性加载），返回实际向量维度（legacy 为配置 EMBED_DIM）"""
    if _bge_enabled():
        model = _load_bge()
        if model is not None:
            return _model_dim(model)
    return _DIM


def dim() -> int:
    """当前向量维度（不主动触发模型加载）"""
    if _bge_model is not None:
        return _model_dim(_bge_model)
    return _DIM


def backend_name() -> str:
    """当前实际生效的编码后端：bge / legacy"""
    return "bge" if _bge_model is not None else "legacy"


def encode(texts: list[str]) -> np.ndarray:
    """文档侧批量编码：list[str] -> (n, dim) float32，L2 归一化"""
    if not texts:
        return np.zeros((0, dim()), dtype="float32")
    if _bge_enabled():
        model = _load_bge()
        if model is not None:
            vecs = model.encode(
                texts, batch_size=32,
                normalize_embeddings=True, show_progress_bar=False,
            )
            return np.asarray(vecs, dtype="float32")
    return np.stack([_legacy_embed(t) for t in texts]).astype("float32")


def encode_query(text: str) -> np.ndarray:
    """查询侧编码：bge 加检索指令前缀，返回 (dim,) L2 归一化向量"""
    if _bge_enabled():
        model = _load_bge()
        if model is not None:
            vecs = model.encode(
                [BGE_QUERY_INSTRUCTION + text],
                normalize_embeddings=True, show_progress_bar=False,
            )
            return np.asarray(vecs, dtype="float32")[0]
    return _legacy_embed(text)


def embed(text: str) -> np.ndarray:
    """兼容旧接口：单条文档侧编码"""
    return encode([text])[0]


# —— 重排 Rerank：BGE 交叉编码器，对召回片段逐对精算相关度 ——
RERANK_MODEL_NAME = "BAAI/bge-reranker-base"
_reranker = None          # 惰性加载的 CrossEncoder 实例
_reranker_failed = False  # 加载失败标记，避免反复重试


def _load_reranker():
    global _reranker, _reranker_failed
    if _reranker is not None:
        return _reranker
    if _reranker_failed:
        return None
    try:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(RERANK_MODEL_NAME, max_length=512)
        logger.info("Rerank 重排模型已加载：%s", RERANK_MODEL_NAME)
        return _reranker
    except Exception as e:  # noqa: BLE001
        _reranker_failed = True
        logger.warning("Rerank 模型加载失败，检索将跳过重排直接用融合排序：%s", e)
        return None


def rerank(query: str, docs: list[str]) -> list[float] | None:
    """交叉编码器重排：返回每条文档与查询的相关度（0~1）；模型不可用时返回 None"""
    if not docs:
        return []
    model = _load_reranker()
    if model is None:
        return None
    try:
        scores = model.predict(
            [[query, d] for d in docs], batch_size=32, show_progress_bar=False,
        )
        scores = np.asarray(scores, dtype="float32")
        # 兼容个别版本返回原始 logits 的情况
        if scores.size and (scores.max() > 1.0 or scores.min() < 0.0):
            scores = 1.0 / (1.0 + np.exp(-scores))
        return scores.tolist()
    except Exception as e:  # noqa: BLE001
        logger.warning("重排失败，退回融合排序：%s", e)
        return None
