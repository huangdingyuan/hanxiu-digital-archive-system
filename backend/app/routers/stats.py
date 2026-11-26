"""数据可视化统计接口：overview / process-flow / time-series / relation-graph / needle-types / inheritor-lineage / completion / export"""
import re
from datetime import datetime
from io import BytesIO
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    CraftProcess, NeedleTechnique, Pattern, Inheritor, MediaResource,
    ProcessNeedle, NeedlePattern, User,
)
from ..response import ok
from ..security import get_current_user, require_role

router = APIRouter(prefix="/api/stats", tags=["stats"])

STATUS_TEXT = {0: "草稿", 1: "待校验", 2: "已校验"}
STATUS_RATE = {0: "0%", 1: "50%", 2: "100%"}
MEDIA_TYPE_TEXT = {"video": "视频", "image": "图片", "audio": "音频", "oral": "口述"}

_HEADER_FONT = Font(bold=True)
_HEADER_FILL = PatternFill("solid", fgColor="D9D9D9")


def _disp_len(text: str) -> int:
    return sum(2 if ord(ch) > 127 else 1 for ch in text)


def _fmt_duration(seconds: float | None) -> str:
    sec = int(seconds or 0)
    if not sec:
        return "-"
    if sec < 60:
        return f"{sec}秒"
    return f"{sec // 60}分{sec % 60:02d}秒"


def _fmt_size(size: int | None) -> str:
    size = size or 0
    if not size:
        return "-"
    for unit, factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= factor:
            return f"{size / factor:.1f}{unit}"
    return f"{size}B"


def _fill_sheet(ws, headers, rows):
    ws.append(headers)
    for cell in ws[1]:
        cell.font = _HEADER_FONT
        cell.fill = _HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
    for row in rows:
        ws.append(row)
    widths = [_disp_len(h) + 2 for h in headers]
    for row in ws.iter_rows(min_row=2):
        for idx, cell in enumerate(row[:len(widths)]):
            val = "" if cell.value is None else str(cell.value)
            widths[idx] = max(widths[idx], _disp_len(val) + 2)
    for idx, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(idx)].width = min(w, 50)


@router.get("/overview")
def overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    verified = db.query(CraftProcess).filter(CraftProcess.status == 2).count()
    pending = db.query(CraftProcess).filter(CraftProcess.status == 1).count()
    total_hours = db.query(CraftProcess.est_hours).all()
    media_count = db.query(MediaResource).count()
    return ok({
        "process_count": db.query(CraftProcess).count(),
        "needle_count": db.query(NeedleTechnique).count(),
        "pattern_count": db.query(Pattern).count(),
        "inheritor_count": db.query(Inheritor).count(),
        "media_count": media_count,
        "verified_count": verified,
        "pending_count": pending,
        "total_hours": round(sum(h[0] or 0 for h in total_hours), 1),
    })


@router.get("/process-flow")
def process_flow(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """十二道工序流程节点（含分支）"""
    rows = (db.query(CraftProcess)
            .order_by(CraftProcess.seq_order, CraftProcess.sub_seq, CraftProcess.branch).all())
    nodes = [{
        "id": p.id, "code": p.code, "name": p.name, "category": p.category,
        "branch": p.branch or "通用", "est_hours": p.est_hours, "status": p.status,
        "seq_order": p.seq_order,
        "seq_display": f"{p.seq_order}-{p.sub_seq}" if p.sub_seq else str(p.seq_order),
    } for p in rows]
    # 通用工序→分支工序的边：同序号不同分支视为分支节点
    edges = []
    seqs = {}
    for n in nodes:
        seqs.setdefault(n["seq_order"], []).append(n)
    for seq, group in seqs.items():
        for n in group[1:]:
            edges.append({"source": group[0]["id"], "target": n["id"]})
        if seq + 1 in seqs:
            edges.append({"source": group[0]["id"], "target": seqs[seq + 1][0]["id"]})
    return ok({"nodes": nodes, "edges": edges})


@router.get("/time-series")
def time_series(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """工艺时序：各工序累计工时分布"""
    rows = (db.query(CraftProcess.name, CraftProcess.est_hours)
            .order_by(CraftProcess.seq_order).all())
    categories = db.query(CraftProcess.category, CraftProcess.est_hours).all()
    cat_hours: dict[str, float] = {}
    for c, h in categories:
        cat_hours[c] = round(cat_hours.get(c, 0) + (h or 0), 1)
    return ok({
        "process_hours": {"names": [r[0] for r in rows], "hours": [r[1] or 0 for r in rows]},
        "category_hours": cat_hours,
        "total_hours": round(sum(r[1] or 0 for r in rows), 1),
    })


@router.get("/relation-graph")
def relation_graph(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """工序—针法—纹样 关联网络图"""
    processes = db.query(CraftProcess).all()
    needles = db.query(NeedleTechnique).all()
    patterns = db.query(Pattern).all()
    nodes = (
        [{"id": f"p{p.id}", "name": p.name, "category": "工序", "symbolSize": 34}
         for p in processes[:12]]
        + [{"id": f"n{n.id}", "name": n.name, "category": "针法", "symbolSize": 22}
           for n in needles]
        + [{"id": f"w{w.id}", "name": w.name, "category": "纹样", "symbolSize": 16}
           for w in patterns[:40]]
    )
    links = []
    for pn in db.query(ProcessNeedle).all():
        links.append({"source": f"p{pn.process_id}", "target": f"n{pn.needle_id}"})
    for np_ in db.query(NeedlePattern).all():
        links.append({"source": f"n{np_.needle_id}", "target": f"w{np_.pattern_id}"})
    return ok({"nodes": nodes, "links": links})


@router.get("/needle-types")
def needle_types(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """针法类型分布（类型 → 数量 / 平均难度）"""
    rows = (db.query(NeedleTechnique.type,
                     func.count(NeedleTechnique.id),
                     func.avg(NeedleTechnique.difficulty))
            .group_by(NeedleTechnique.type)
            .order_by(func.count(NeedleTechnique.id).desc()).all())
    items = [{"type": (t or "未分类"), "count": c, "avg_difficulty": round(float(d or 0), 1)}
             for t, c, d in rows]
    return ok({"items": items, "total": sum(i["count"] for i in items)})


_CN_DIGITS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def _parse_lineage(lineage: str) -> tuple[str, int]:
    """从「汉绣第四代传人·任氏一脉」解析出（流派, 代际）"""
    text = (lineage or "").strip()
    m = re.search(r"第([一二三四五六七八九十\d]+)代", text)
    gen = 0
    if m:
        s = m.group(1)
        gen = int(s) if s.isdigit() else _CN_DIGITS.get(s, 0)
    school = text.split("·")[-1].strip() or "未分流派"
    return school, gen


@router.get("/inheritor-lineage")
def inheritor_lineage(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """传承谱系关系图：汉绣 → 流派 → 代际 → 传承人"""
    inheritors = db.query(Inheritor).order_by(Inheritor.code).all()
    nodes: list[dict] = [{"id": "root", "name": "汉绣传承谱系", "category": "谱系",
                          "value": f"共 {len(inheritors)} 位在册传承人"}]
    links: list[dict] = []
    schools: dict[str, str] = {}   # 流派 → 节点 id
    gens: dict[tuple[str, int], str] = {}

    def gen_label(school: str, gen: int) -> str:
        return f"{school}·第{gen}代" if gen else school

    for it in inheritors:
        school, gen = _parse_lineage(it.lineage or "")
        sid = schools.get(school)
        if sid is None:
            sid = f"school:{school}"
            schools[school] = sid
            nodes.append({"id": sid, "name": school, "category": "流派", "value": ""})
            links.append({"source": "root", "target": sid})
        gid = gens.get((school, gen))
        if gid is None:
            gid = f"gen:{school}:{gen}"
            gens[(school, gen)] = gid
            nodes.append({"id": gid, "name": gen_label(school, gen), "category": "代际", "value": ""})
            links.append({"source": sid, "target": gid})
        iid = f"inh:{it.id}"
        nodes.append({"id": iid, "name": it.name, "category": "传承人",
                      "value": f"{it.title}｜{it.code or ''}".strip("｜")})
        links.append({"source": gid, "target": iid})
    return ok({"nodes": nodes, "links": links})


@router.get("/completion")
def completion(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """著录完成度"""
    processes = db.query(CraftProcess).all()
    needles = db.query(NeedleTechnique).all()
    patterns = db.query(Pattern).all()
    media = db.query(MediaResource).all()

    def stat(rows):
        total = len(rows)
        return {
            "total": total,
            "draft": sum(1 for r in rows if r.status == 0),
            "pending": sum(1 for r in rows if r.status == 1),
            "verified": sum(1 for r in rows if r.status == 2),
            "rate": round(sum(1 for r in rows if r.status == 2) / total * 100, 1) if total else 0,
        }

    return ok({
        "process": stat(processes),
        "needle": stat(needles),
        "pattern": stat(patterns),
        "media": {
            "total": len(media),
            "pending": sum(1 for r in media if r.status == 0),
            "verified": sum(1 for r in media if r.status == 1),
            "rate": round(sum(1 for r in media if r.status == 1) / len(media) * 100, 1)
                    if media else 0,
        },
    })


@router.get("/export")
def export_report(
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
):
    """导出五张统计工作表的 Excel 报表（仅 admin/editor）"""
    processes = (db.query(CraftProcess)
                 .order_by(CraftProcess.seq_order, CraftProcess.sub_seq, CraftProcess.branch).all())
    process_rows = [[
        p.code, p.name, p.branch or "通用", round(p.est_hours or 0, 1),
        STATUS_TEXT.get(p.status, p.status), STATUS_RATE.get(p.status, "-"),
    ] for p in processes]

    needle_rows = [[
        n.code, n.name, n.difficulty, STATUS_TEXT.get(n.status, n.status),
    ] for n in db.query(NeedleTechnique).order_by(NeedleTechnique.id).all()]

    skills: dict[int, set] = {}
    skill_rows = (
        db.query(MediaResource.inheritor_id, NeedleTechnique.name)
        .join(CraftProcess, MediaResource.process_id == CraftProcess.id)
        .join(ProcessNeedle, ProcessNeedle.process_id == CraftProcess.id)
        .join(NeedleTechnique, NeedleTechnique.id == ProcessNeedle.needle_id)
        .filter(MediaResource.inheritor_id.isnot(None), MediaResource.deleted == 0)
        .all()
    )
    for iid, nname in skill_rows:
        skills.setdefault(iid, set()).add(nname)
    inheritor_rows = [[
        i.name, i.gender or "-", i.title or "-",
        "、".join(sorted(skills.get(i.id, set()))),
    ] for i in db.query(Inheritor).order_by(Inheritor.id).all()]

    pattern_rows = [[
        w.code, w.name, w.era or "-", w.motif or "-",
    ] for w in db.query(Pattern).order_by(Pattern.id).all()]

    media_rows = [[
        m.code or "-", m.title,
        MEDIA_TYPE_TEXT.get(m.media_type, m.media_type or "-"),
        _fmt_duration(m.duration), _fmt_size(m.filesize), pname or "-",
    ] for m, pname in (
        db.query(MediaResource, CraftProcess.name)
        .outerjoin(CraftProcess, MediaResource.process_id == CraftProcess.id)
        .filter(MediaResource.deleted == 0)
        .order_by(MediaResource.id).all()
    )]

    wb = Workbook()
    default_sheet = wb.active
    for title, headers, rows in (
        ("工序统计", ["编号", "名称", "分支", "工时（小时）", "状态", "完成度"], process_rows),
        ("针法统计", ["编号", "名称", "难度", "状态"], needle_rows),
        ("传承人统计", ["姓名", "性别", "级别", "擅长针法"], inheritor_rows),
        ("纹样统计", ["编号", "名称", "时代", "题材母题"], pattern_rows),
        ("多媒体统计", ["编号", "标题", "类型", "时长", "大小", "关联工序"], media_rows),
    ):
        _fill_sheet(wb.create_sheet(title), headers, rows)
    wb.remove(default_sheet)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"档案统计报表_{datetime.now():%Y%m%d}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"stats_report_{datetime.now():%Y%m%d}.xlsx\"; "
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )
