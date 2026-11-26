"""RAG 问答效果评估：忠实度 / 上下文精确率 / 上下文召回率 / 检索命中率 / 拒答准确率

用法（在 backend 容器内）：
    docker exec hanxiu-backend python -m tests.rag_eval
报告默认写入 uploads/rag_eval_report.md（宿主机 backend/uploads/rag_eval_report.md）
"""
import asyncio
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from langchain_openai import ChatOpenAI

from app.config import settings
from app.rag import kb, llm

TOP_K = 6
OUT_PATH = Path("uploads/rag_eval_report.md")

# 评测集：in-scope 题目给出参考答案与标准档案编号；out-of-scope 期望明确拒答
DATASET = [
    {
        "q": "勾线压针有哪些注意事项？",
        "gold": ["HX-GX-008"],
        "ref": "勾线不可压住过渡区；金线勾边需用钉线固定，防止起翘。",
    },
    {
        "q": "打底铺绣为什么要控制铺底厚度？",
        "gold": ["HX-GX-006"],
        "ref": "铺底不宜过厚，以免后续套色起鼓；换色时需要藏好线头。",
    },
    {
        "q": "上绷整形需要用到哪些工具？",
        "gold": ["HX-GX-004"],
        "ref": "木绷架、绷布、绳索或钉枪、木槌、直角尺。",
    },
    {
        "q": "分色铺绣怎样避免出现硬边？",
        "gold": ["HX-GX-007"],
        "ref": "色块交界处用套针、掺针分层过渡，由深到浅逐层套入，过渡区针距渐密，同色系至少铺三层。",
    },
    {
        "q": "汉绣共有多少道工序？分别是什么？",
        "gold": ["HX-GX-ALL"],
        "ref": "共 12 道工序：绣前准备、画稿设计、选料裁剪、上绷整形、配线染色、打底铺绣、分色铺绣、勾线压针、服饰纹样绣制、人物开脸、双面绣对针、装裱收尾。",
    },
    {
        "q": "汉绣有哪些针法类型？",
        "gold": ["HX-ZF-ALL"],
        "ref": "针法类型包括基础针法、晕色针法、勾线针法、点缀针法、现代针法、金线针法、特殊针法、写实针法、装饰针法等。",
    },
    {
        "q": "平针的难度是几级？",
        "gold": ["HX-ZF-001"],
        "ref": "平针属于基础针法，难度 1 级。",
    },
    {
        "q": "汉绣有哪些传承人？",
        "gold": ["HX-CR-ALL"],
        "ref": "在册传承人共 5 位：黄巧云、任明华、李素珍、陈绣云、王金凤，分属任氏一脉与沈氏一脉。",
    },
    {
        "q": "汉绣纹样的题材母题有哪些？",
        "gold": ["HX-WY-ALL"],
        "ref": "纹样题材母题涵盖龙凤、花鸟、人物、几何等类别，共若干条已校验纹样。",
    },
    {
        "q": "配线染色为什么要求同批一次染完？",
        "gold": ["HX-GX-005"],
        "ref": "同批丝线须一次染毕，避免不同批次产生色差；固色后阴干，不可暴晒。",
    },
    {
        "q": "如何用 Python 写一个快速排序？",
        "gold": [],
        "expect_refusal": True,
    },
    {
        "q": "今天武汉的天气怎么样？",
        "gold": [],
        "expect_refusal": True,
    },
    {
        "q": "秦始皇是哪一年统一六国的？",
        "gold": [],
        "expect_refusal": True,
    },
]

JUDGE_PROMPT = """你是 RAG 系统评测员，只输出 JSON，不要输出任何其他文字。

【问题】{q}
【参考答案】{ref}
【检索片段】
{ctx}
【生成答案】{ans}

请给出三项 0~1 之间的分数（保留两位小数）：
- context_precision：检索片段中与问题相关、且对回答问题有帮助的片段占比（相关片段数 ÷ 片段总数）
- context_recall：参考答案中的关键要点被检索片段覆盖的比例
- faithfulness：生成答案中的事实陈述能被检索片段支持的比例；出现片段之外的编造内容应显著扣分

只输出：{{"context_precision": 0.0, "context_recall": 0.0, "faithfulness": 0.0}}"""


def _judge_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.LLM_AUX_MODEL,
        api_key=settings.LLM_API_KEY,
        base_url=settings.LLM_BASE_URL,
        temperature=0,
        timeout=90,
    )


async def _judge(judge: ChatOpenAI, q: str, ref: str, ctx: str, ans: str) -> dict:
    prompt = JUDGE_PROMPT.format(q=q, ref=ref, ctx=ctx, ans=ans)
    try:
        msg = await judge.ainvoke(prompt)
        text = msg.content if isinstance(msg.content, str) else str(msg.content)
        m = re.search(r"\{[\s\S]*\}", text)
        data = json.loads(m.group(0)) if m else {}
        return {
            "context_precision": float(data.get("context_precision", 0)),
            "context_recall": float(data.get("context_recall", 0)),
            "faithfulness": float(data.get("faithfulness", 0)),
        }
    except Exception as e:  # noqa: BLE001
        print(f"  [judge 失败] {e}")
        return {"context_precision": 0.0, "context_recall": 0.0, "faithfulness": 0.0}


async def main() -> None:
    kb.load()
    judge = _judge_model()
    rows, in_scope, refusal_total, refusal_ok = [], [], 0, 0

    for i, item in enumerate(DATASET, 1):
        q = item["q"]
        hits = kb.retrieve(q, top_k=TOP_K)
        codes = [h["source_code"] for h in hits]
        hit = any(g in codes for g in item["gold"]) if item["gold"] else None
        print(f"[{i}/{len(DATASET)}] {q}  召回 {len(hits)} 条 {'✓' if hit else ''}")

        if item.get("expect_refusal"):
            refusal_total += 1
            refused = not hits
            refusal_ok += int(refused)
            rows.append({"q": q, "hit": "-", "cp": "-", "cr": "-", "faith": "-",
                         "refused": "是" if refused else "否"})
            OUT_PATH.with_name("rag_eval_raw.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
            continue

        context = "\n\n".join(
            f"片段{j + 1}（{h['source_code']} {h['source_name']}/{h['field_name']}）：{h['content']}"
            for j, h in enumerate(hits)
        )
        answer = await llm.chat_answer(q, context)
        scores = await _judge(judge, q, item["ref"], context or "（无）", answer)
        in_scope.append(scores)
        rows.append({"q": q, "hit": "是" if hit else "否", **scores, "refused": "-"})
        OUT_PATH.with_name("rag_eval_raw.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    def avg(key: str) -> float:
        return round(sum(s[key] for s in in_scope) / len(in_scope), 3) if in_scope else 0.0

    lines = [
        "# RAG 问答效果评估报告",
        "",
        f"- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"- 评测题量：{len(DATASET)}（领域内 {len(in_scope)} 题，越界 {refusal_total} 题）",
        f"- 召回深度：top_k = {TOP_K}",
        "",
        "## 汇总指标",
        "",
        "| 指标 | 得分 |",
        "| --- | --- |",
        f"| 忠实度（Faithfulness） | {avg('faithfulness'):.3f} |",
        f"| 上下文精确率（Context Precision） | {avg('context_precision'):.3f} |",
        f"| 上下文召回率（Context Recall） | {avg('context_recall'):.3f} |",
        f"| 检索命中率（Hit Rate） | {sum(1 for r in rows if r['hit'] == '是') / max(len(in_scope), 1):.3f} |",
        f"| 拒答准确率（Refusal Accuracy） | {refusal_ok}/{refusal_total} |",
        "",
        "## 逐题结果",
        "",
        "| # | 问题 | 检索命中 | 忠实度 | 上下文精确率 | 上下文召回率 | 拒答 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for i, r in enumerate(rows, 1):
        fmt = lambda v: f"{v:.2f}" if isinstance(v, float) else v  # noqa: E731
        lines.append(f"| {i} | {r['q']} | {r['hit']} | {fmt(r.get('faithfulness', '-'))} | "
                     f"{fmt(r.get('context_precision', '-'))} | {fmt(r.get('context_recall', '-'))} | {r['refused']} |")
    report = "\n".join(lines) + "\n"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(report, encoding="utf-8")
    print("\n" + report)
    print(f"报告已写入 {OUT_PATH}")


if __name__ == "__main__":
    if not settings.LLM_API_KEY:
        sys.exit("未配置 LLM_API_KEY，无法调用评测模型")
    asyncio.run(main())
