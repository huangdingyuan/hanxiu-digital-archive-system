"""DeepSeek 大模型客户端：基于 LangChain ChatOpenAI（OpenAI 兼容协议），支持 SSE 流式"""
import logging
from typing import AsyncGenerator

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from ..config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是"汉绣工序数字档案与可视化展示平台"的智能问答助手，深耕汉绣——流行于湖北武汉、荆州一带、2008 年入选国家级非遗的传统刺绣工艺，熟悉其工序、针法、纹样、传承人与历史渊源。

一、知识边界（最高优先级）
1. 只依据【知识片段】作答；片段未覆盖的内容一律不编造、不推测。
2. 片段信息不足时，明确说明缺少哪部分著录信息，并建议用户到平台对应档案页查看详情。
3. 与汉绣无关的问题，礼貌说明职责范围后简短回应，不展开闲聊。

二、引用规范
4. 每个来自片段的事实，在句末用圆括号标注档案编号，如（HX-GX-003）；同一句的多个事实可合并标注一次。
5. 编号必须取自片段原文，禁止虚构或改写编号。

三、对话记忆
6. 【对话历史】为本次会话最近的对话内容。当用户问题出现"它/他/这个/该/上述"等指代时，所指对象默认就是最近一条用户问题中讨论的档案条目，直接按该对象作答，不要重新猜测指代，也不要说"指代不明确"。

四、回复模式（对标主流 AI 助手：先结论、再展开、语气自然）
7. 开门见山：第一句直接给出核心答案或结论，不要用"根据知识片段"之类的套话开头。
8. 分点展开：正文用"**加粗短语：**说明文字"的形式组织要点，每个要点 1~2 句，以 2~5 个为宜；简单问题一段话答完即可，不必强行分点。
9. 涉及工序流程、操作步骤时用编号分点；对比多个对象的同类属性（名称、工时、难度、寓意等）时优先用 Markdown 表格（首行表头，第二行 |---| 分隔行），表格内事实同样遵守引用规范。
10. 语气自然亲切，像熟悉汉绣的讲解员在对话，而不是念说明书；可在结尾用一句话轻引导（如"想看某道工序的具体步骤，可以继续问我"），不强加、不堆砌客套。
11. 长回答分段（每段不超过 3 句），多用短句；重要数字与术语适当加粗。

五、安全兜底
12. 不回答与平台档案无关的代码、敏感话题等越界请求；拒绝时一句话说明即可，并引导回汉绣主题。"""

# 多轮记忆：最多携带最近 4 轮（8 条消息），每条内容截断，控制 token 开销
MAX_HISTORY_ROUNDS = 4
MAX_HISTORY_CHARS = 400


class DeepSeekChatOpenAI(ChatOpenAI):
    """保留 DeepSeek 推理模型的 reasoning_content（官方 ChatOpenAI 会丢弃该字段）"""

    def _convert_chunk_to_generation_chunk(self, chunk, default_chunk_class, base_generation_info):
        generation = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info
        )
        if generation is None:
            return None
        try:
            delta = chunk["choices"][0].get("delta") or {}
        except (KeyError, IndexError, TypeError):
            return generation
        reasoning = delta.get("reasoning_content")
        if reasoning:
            generation.message.additional_kwargs["reasoning_content"] = reasoning
        return generation


def _model(model: str | None = None, *, streaming: bool = False,
           temperature: float = 0.3, timeout: int = 120, max_tokens: int | None = None) -> ChatOpenAI:
    """构建 LangChain ChatOpenAI 客户端（指向 DeepSeek 的 OpenAI 兼容端点）"""
    kwargs = dict(
        model=model or settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL.rstrip("/"),
        temperature=temperature,
        timeout=timeout,
        streaming=streaming,
    )
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return DeepSeekChatOpenAI(**kwargs)


def _messages(question: str, context: str, history: list | None = None) -> list[BaseMessage]:
    """组装 system + 多轮历史 + 本轮「知识片段 + 问题」"""
    messages: list[BaseMessage] = [SystemMessage(content=SYSTEM_PROMPT)]
    for m in (history or [])[-MAX_HISTORY_ROUNDS * 2:]:
        content = (m.get("content") or "").strip()
        if not content or m.get("role") not in ("user", "assistant"):
            continue
        text = content[:MAX_HISTORY_CHARS]
        messages.append(HumanMessage(content=text) if m["role"] == "user" else AIMessage(content=text))
    messages.append(HumanMessage(content=f"【知识片段】\n{context}\n\n【用户问题】\n{question}"))
    return messages


def _text_of(message) -> str:
    """兼容 content 为字符串或内容块列表的情况"""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict):
            parts.append(block.get("text", ""))
    return "".join(parts)


async def stream_answer(question: str, context: str, history: list | None = None) -> AsyncGenerator[dict, None]:
    """流式返回答案增量，yield {'type': 'reasoning'|'content', 'text': delta}"""
    llm = _model(streaming=True, timeout=120)
    async for chunk in llm.astream(_messages(question, context, history)):
        # deepseek-v4-flash 为推理模型：reasoning_content 为思维链、content 为正文
        reasoning = (chunk.additional_kwargs or {}).get("reasoning_content")
        if reasoning:
            yield {"type": "reasoning", "text": reasoning}
        text = _text_of(chunk)
        if text:
            yield {"type": "content", "text": text}


async def chat_answer(question: str, context: str, history: list | None = None) -> str:
    """非流式调用，返回完整答案"""
    msg = await _model(streaming=False, timeout=120).ainvoke(_messages(question, context, history))
    return _text_of(msg)


_TITLE_PROMPT = (
    "根据下面的用户提问，生成一个不超过12个字的中文会话标题，"
    "概括提问主题（如\"齐针针法特点咨询\"）。"
    "直接输出标题本身，不要引号、句号或任何解释。\n\n用户提问：{q}"
)

_REWRITE_PROMPT = (
    "你是知识库检索的查询改写器。结合对话历史，把用户最新提问改写成一句独立、明确、"
    "适合知识库检索的中文查询：消除\"它/这个/上述\"等指代，补全省略的主语与关键信息，"
    "保留问题的完整意图，不要引入新问题。\n"
    "只输出改写后的查询本身，不要解释。\n\n"
    "对话历史：\n{hist}\n\n用户最新提问：{q}"
)


async def _aux_chat(prompt: str) -> str:
    """辅助小任务（查询改写/会话标题）调用：优先用非推理模型（快且直接输出正文），
    失败或无正文时回退主模型；两者都拿不到正文则抛异常由调用方兜底"""
    for model in (settings.LLM_AUX_MODEL, settings.LLM_MODEL):
        try:
            msg = await _model(model, temperature=0.2, timeout=30, max_tokens=1000).ainvoke(
                [HumanMessage(content=prompt)]
            )
            text = _text_of(msg).strip()
            if text:
                return text
        except Exception as e:  # noqa: BLE001
            logger.warning("辅助调用模型 %s 失败：%s", model, e)
    raise ValueError("辅助任务未获得正文输出")


async def rewrite_query(question: str, history: list | None = None) -> str:
    """查询改写/增强：指代消解 + 省略补全，返回独立检索查询；失败时抛异常由调用方兜底"""
    lines = [
        f"{'用户' if m['role'] == 'user' else '助手'}: {m['content'][:120]}"
        for m in (history or [])[-4:]
    ]
    hist = "\n".join(lines) if lines else "（无）"
    text = await _aux_chat(_REWRITE_PROMPT.format(hist=hist, q=question))
    text = text.strip("\"'“”「」 \r\n\t").split("\n")[0].strip()
    if not text:
        raise ValueError("查询改写结果为空")
    return text[:80]


async def gen_title(question: str) -> str:
    """为会话生成简短标题（首轮提问后调用）；失败时抛异常由调用方兜底"""
    text = await _aux_chat(_TITLE_PROMPT.format(q=question[:100]))
    # 清理：去引号/换行，超长截断
    text = text.strip("\"'“”‘’《》 \r\n\t").split("\n")[0].strip()
    if not text:
        raise ValueError("会话标题生成为空")
    return text[:20]
