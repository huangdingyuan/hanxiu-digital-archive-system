"""工序档案接口：CRUD / 状态流转 / 导出"""
import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import CraftProcess, ProcessNeedle, User
from ..response import ok, page
from ..schemas import ProcessIn, ProcessStatusPatch, ProcessUpdate
from ..security import get_current_user, require_role
from ..utils import log_action, serialize_process

router = APIRouter(prefix="/api/processes", tags=["processes"])

STATUS_FLOW = {0: [1], 1: [0, 2], 2: [1]}  # 草稿→待校验→已校验（可回退）


def _assign_sub_seq(db: Session, branch: str, seq_order: int, pid: int | None = None) -> int:
    """分支工序自动分配组内序号：同 seq_order 的分支按录入顺序递增；通用分支为 0"""
    if branch == "通用":
        return 0
    q = (db.query(CraftProcess)
         .filter(CraftProcess.branch == branch, CraftProcess.seq_order == seq_order))
    if pid:
        q = q.filter(CraftProcess.id != pid)
    return (q.count() or 0) + 1


@router.get("")
def list_processes(
    page_no: int = Query(1, alias="page"),
    page_size: int = Query(10, alias="page_size"),
    keyword: str = "",
    category: str = "",
    status: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(CraftProcess)
    if keyword:
        q = q.filter(or_(CraftProcess.name.contains(keyword),
                         CraftProcess.code.contains(keyword)))
    if category:
        q = q.filter(CraftProcess.category == category)
    if status is not None:
        q = q.filter(CraftProcess.status == status)
    total = q.count()
    rows = (q.order_by(CraftProcess.seq_order, CraftProcess.sub_seq)
             .offset((page_no - 1) * page_size).limit(page_size).all())
    return page([serialize_process(r, db) for r in rows], total)


@router.get("/export")
def export_processes(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
):
    rows = (db.query(CraftProcess)
            .order_by(CraftProcess.seq_order, CraftProcess.sub_seq).all())
    if format == "csv":
        buf = io.StringIO()
        buf.write("\ufeff")  # BOM 让 Excel 识别 UTF-8
        writer = csv.writer(buf)
        writer.writerow(["档案编号", "工序名称", "分类", "分支", "顺序", "累计工时(h)", "著录状态", "描述"])
        status_text = {0: "草稿", 1: "待校验", 2: "已校验"}
        for r in rows:
            seq_disp = f"{r.seq_order}-{r.sub_seq}" if r.sub_seq else str(r.seq_order)
            writer.writerow([r.code, r.name, r.category, r.branch, seq_disp,
                             r.est_hours, status_text.get(r.status, r.status), r.description])
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=processes.csv"},
        )
    # xlsx：输出简化 XML 表（无三方依赖的 SpreadsheetML 2003 格式）
    xml_rows = [
        "<Row><Cell><Data ss:Type=\"String\">档案编号</Data></Cell>"
        "<Cell><Data ss:Type=\"String\">工序名称</Data></Cell>"
        "<Cell><Data ss:Type=\"String\">分类</Data></Cell>"
        "<Cell><Data ss:Type=\"String\">累计工时(h)</Data></Cell>"
        "<Cell><Data ss:Type=\"String\">著录状态</Data></Cell></Row>"
    ]
    for r in rows:
        xml_rows.append(
            f"<Row><Cell><Data ss:Type=\"String\">{r.code}</Data></Cell>"
            f"<Cell><Data ss:Type=\"String\">{r.name}</Data></Cell>"
            f"<Cell><Data ss:Type=\"String\">{r.category}</Data></Cell>"
            f"<Cell><Data ss:Type=\"Number\">{r.est_hours}</Data></Cell>"
            f"<Cell><Data ss:Type=\"String\">{['草稿', '待校验', '已校验'][r.status]}</Data></Cell></Row>"
        )
    xml = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
           "<Workbook xmlns=\"urn:schemas-microsoft-com:office:spreadsheet\" "
           "xmlns:ss=\"urn:schemas-microsoft-com:office:spreadsheet\">"
           "<Worksheet ss:Name=\"工序档案\"><Table>" + "".join(xml_rows) +
           "</Table></Worksheet></Workbook>")
    return StreamingResponse(
        iter([xml]),
        media_type="application/vnd.ms-excel",
        headers={"Content-Disposition": "attachment; filename=processes.xls"},
    )


@router.get("/{pid}")
def get_process(pid: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    p = db.get(CraftProcess, pid)
    if not p:
        raise HTTPException(404, "工序档案不存在")
    return ok(serialize_process(p, db))


@router.post("")
def create_process(
    body: ProcessIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
    request: Request = None,
):
    next_no = (db.query(CraftProcess).count() or 0) + 1
    while db.query(CraftProcess).filter(CraftProcess.code == f"HX-GX-{next_no:03d}").count():
        next_no += 1
    p = CraftProcess(
        code=f"HX-GX-{next_no:03d}", name=body.name, category=body.category,
        seq_order=body.seq_order, branch=body.branch, est_hours=body.est_hours,
        sub_seq=_assign_sub_seq(db, body.branch, body.seq_order),
        description=body.description, tools_materials=body.tools_materials,
        operation_points=body.operation_points, notes=body.notes,
        recorder_id=body.recorder_id, status=body.status,
    )
    db.add(p)
    db.flush()
    for nid in body.needle_ids:
        db.add(ProcessNeedle(process_id=p.id, needle_id=nid))
    db.commit()
    log_action(db, request, user, "create_process", f"新建工序档案 {p.code} {p.name}")
    db.commit()
    return ok(serialize_process(p, db), message="创建成功")


@router.put("/{pid}")
def update_process(
    pid: int, body: ProcessUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
    request: Request = None,
):
    p = db.get(CraftProcess, pid)
    if not p:
        raise HTTPException(404, "工序档案不存在")
    data = body.model_dump(exclude_unset=True)
    # 基础字段：仅更新提交的字段（支持局部更新）
    for field in ("name", "category", "seq_order", "branch", "est_hours", "description",
                  "tools_materials", "operation_points", "notes", "recorder_id"):
        if field in data:
            setattr(p, field, data[field])
    if "status" in data and data["status"] in (0, 1, 2):
        p.status = data["status"]
    # 分支/顺序变更时重算组内序号
    if "seq_order" in data or "branch" in data:
        p.sub_seq = _assign_sub_seq(db, data.get("branch", p.branch), data.get("seq_order", p.seq_order), pid=pid)
    # 关联针法：仅在提交 needle_ids 时重建
    if "needle_ids" in data and data["needle_ids"] is not None:
        db.query(ProcessNeedle).filter(ProcessNeedle.process_id == pid).delete()
        for nid in data["needle_ids"]:
            db.add(ProcessNeedle(process_id=pid, needle_id=nid))
    log_action(db, request, user, "update_process", f"修改工序档案 {p.code}")
    db.commit()
    return ok(serialize_process(p, db), message="更新成功")


@router.patch("/{pid}/status")
def patch_status(
    pid: int, body: ProcessStatusPatch,
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin", "editor")),
    request: Request = None,
):
    p = db.get(CraftProcess, pid)
    if not p:
        raise HTTPException(404, "工序档案不存在")
    if body.status not in STATUS_FLOW.get(p.status, []):
        raise HTTPException(400, f"不允许的状态流转：{p.status} → {body.status}")
    p.status = body.status
    log_action(db, request, user, "process_status",
               f"工序 {p.code} 状态流转为 {body.status}")
    db.commit()
    return ok({"id": p.id, "status": p.status}, message="状态已更新")


@router.delete("/{pid}")
def delete_process(
    pid: int, db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
    request: Request = None,
):
    p = db.get(CraftProcess, pid)
    if not p:
        raise HTTPException(404, "工序档案不存在")
    db.delete(p)
    db.query(ProcessNeedle).filter(ProcessNeedle.process_id == pid).delete()
    log_action(db, request, user, "delete_process", f"删除工序档案 {p.code}")
    db.commit()
    return ok(message="删除成功")
