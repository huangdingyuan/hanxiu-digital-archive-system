"""针法 / 纹样 / 传承人 接口"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import NeedleTechnique, Pattern, Inheritor, NeedlePattern, User
from ..response import ok, page
from ..schemas import NeedleIn, PatternIn, InheritorIn
from ..security import get_current_user, require_role
from ..utils import log_action, serialize_needle, serialize_pattern, serialize_inheritor

router = APIRouter(prefix="/api/needles", tags=["needles"])
pattern_router = APIRouter(prefix="/api/patterns", tags=["patterns"])
inheritor_router = APIRouter(prefix="/api/inheritors", tags=["inheritors"])


def _next_code(db: Session, model, prefix: str) -> str:
    n = (db.query(model).count() or 0) + 1
    while db.query(model).filter(model.code == f"{prefix}-{n:03d}").count():
        n += 1
    return f"{prefix}-{n:03d}"


# ---------- 针法 ----------
@router.get("")
def list_needles(
    page_no: int = Query(1, alias="page"), page_size: int = Query(10, alias="page_size"),
    keyword: str = "", type: str = "", status: int | None = None,
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    q = db.query(NeedleTechnique)
    if keyword:
        q = q.filter(or_(NeedleTechnique.name.contains(keyword),
                         NeedleTechnique.code.contains(keyword)))
    if type:
        q = q.filter(NeedleTechnique.type == type)
    if status is not None:
        q = q.filter(NeedleTechnique.status == status)
    total = q.count()
    rows = q.order_by(NeedleTechnique.code).offset((page_no - 1) * page_size).limit(page_size).all()
    return page([serialize_needle(r, db) for r in rows], total)


@router.get("/types")
def needle_types(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(NeedleTechnique.type).distinct().all()
    return ok([r[0] for r in rows if r[0]])


@router.get("/{nid}")
def get_needle(nid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    n = db.get(NeedleTechnique, nid)
    if not n:
        raise HTTPException(404, "针法档案不存在")
    return ok(serialize_needle(n, db))


@router.post("")
def create_needle(body: NeedleIn, db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin", "editor")),
                  request: Request = None):
    n = NeedleTechnique(code=_next_code(db, NeedleTechnique, "HX-ZF"), **body.model_dump(exclude={"pattern_ids"}))
    db.add(n)
    db.flush()
    for pid in body.pattern_ids:
        db.add(NeedlePattern(needle_id=n.id, pattern_id=pid))
    db.commit()
    log_action(db, request, user, "create_needle", f"新建针法 {n.code} {n.name}")
    db.commit()
    return ok(serialize_needle(n, db), message="创建成功")


@router.put("/{nid}")
def update_needle(nid: int, body: NeedleIn, db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin", "editor")),
                  request: Request = None):
    n = db.get(NeedleTechnique, nid)
    if not n:
        raise HTTPException(404, "针法档案不存在")
    for k, v in body.model_dump(exclude={"pattern_ids"}).items():
        setattr(n, k, v)
    db.query(NeedlePattern).filter(NeedlePattern.needle_id == nid).delete()
    for pid in body.pattern_ids:
        db.add(NeedlePattern(needle_id=nid, pattern_id=pid))
    log_action(db, request, user, "update_needle", f"修改针法 {n.code}")
    db.commit()
    return ok(serialize_needle(n, db), message="更新成功")


@router.delete("/{nid}")
def delete_needle(nid: int, db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin")), request: Request = None):
    n = db.get(NeedleTechnique, nid)
    if not n:
        raise HTTPException(404, "针法档案不存在")
    db.delete(n)
    db.query(NeedlePattern).filter(NeedlePattern.needle_id == nid).delete()
    log_action(db, request, user, "delete_needle", f"删除针法 {n.code}")
    db.commit()
    return ok(message="删除成功")


# ---------- 纹样 ----------
@pattern_router.get("")
def list_patterns(
    page_no: int = Query(1, alias="page"), page_size: int = Query(10, alias="page_size"),
    keyword: str = "", motif: str = "", era: str = "",
    db: Session = Depends(get_db), user: User = Depends(get_current_user),
):
    q = db.query(Pattern)
    if keyword:
        q = q.filter(or_(Pattern.name.contains(keyword), Pattern.code.contains(keyword)))
    if motif:
        q = q.filter(Pattern.motif.contains(motif))
    if era:
        q = q.filter(Pattern.era == era)
    total = q.count()
    rows = q.order_by(Pattern.code).offset((page_no - 1) * page_size).limit(page_size).all()
    return page([serialize_pattern(r) for r in rows], total)


@pattern_router.get("/eras")
def pattern_eras(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Pattern.era).distinct().all()
    return ok([r[0] for r in rows if r[0]])


@pattern_router.get("/{pid}")
def get_pattern(pid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    p = db.get(Pattern, pid)
    if not p:
        raise HTTPException(404, "纹样档案不存在")
    return ok(serialize_pattern(p))


@pattern_router.post("")
def create_pattern(body: PatternIn, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin", "editor")),
                   request: Request = None):
    p = Pattern(code=_next_code(db, Pattern, "HX-WY"), **body.model_dump())
    db.add(p)
    db.commit()
    log_action(db, request, user, "create_pattern", f"新建纹样 {p.code} {p.name}")
    db.commit()
    return ok(serialize_pattern(p), message="创建成功")


@pattern_router.put("/{pid}")
def update_pattern(pid: int, body: PatternIn, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin", "editor")),
                   request: Request = None):
    p = db.get(Pattern, pid)
    if not p:
        raise HTTPException(404, "纹样档案不存在")
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    log_action(db, request, user, "update_pattern", f"修改纹样 {p.code}")
    db.commit()
    return ok(serialize_pattern(p), message="更新成功")


@pattern_router.delete("/{pid}")
def delete_pattern(pid: int, db: Session = Depends(get_db),
                   user: User = Depends(require_role("admin")), request: Request = None):
    p = db.get(Pattern, pid)
    if not p:
        raise HTTPException(404, "纹样档案不存在")
    db.delete(p)
    db.query(NeedlePattern).filter(NeedlePattern.pattern_id == pid).delete()
    log_action(db, request, user, "delete_pattern", f"删除纹样 {p.code}")
    db.commit()
    return ok(message="删除成功")


# ---------- 传承人 ----------
@inheritor_router.get("")
def list_inheritors(
    page_no: int = Query(1, alias="page"), page_size: int = Query(10, alias="page_size"),
    keyword: str = "", db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    q = db.query(Inheritor)
    if keyword:
        q = q.filter(or_(Inheritor.name.contains(keyword),
                         Inheritor.lineage.contains(keyword)))
    total = q.count()
    rows = q.order_by(Inheritor.code).offset((page_no - 1) * page_size).limit(page_size).all()
    return page([serialize_inheritor(r) for r in rows], total)


@inheritor_router.get("/all")
def all_inheritors(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Inheritor).order_by(Inheritor.code).all()
    return ok([serialize_inheritor(r) for r in rows])


@inheritor_router.get("/{iid}")
def get_inheritor(iid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    it = db.get(Inheritor, iid)
    if not it:
        raise HTTPException(404, "传承人不存在")
    return ok(serialize_inheritor(it))


@inheritor_router.post("")
def create_inheritor(body: InheritorIn, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "editor")),
                     request: Request = None):
    it = Inheritor(code=_next_code(db, Inheritor, "HX-CR"), **body.model_dump())
    db.add(it)
    db.commit()
    log_action(db, request, user, "create_inheritor", f"新建传承人 {it.name}")
    db.commit()
    return ok(serialize_inheritor(it), message="创建成功")


@inheritor_router.put("/{iid}")
def update_inheritor(iid: int, body: InheritorIn, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "editor")),
                     request: Request = None):
    it = db.get(Inheritor, iid)
    if not it:
        raise HTTPException(404, "传承人不存在")
    for k, v in body.model_dump().items():
        setattr(it, k, v)
    log_action(db, request, user, "update_inheritor", f"修改传承人 {it.name}")
    db.commit()
    return ok(serialize_inheritor(it), message="更新成功")


@inheritor_router.delete("/{iid}")
def delete_inheritor(iid: int, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin")), request: Request = None):
    it = db.get(Inheritor, iid)
    if not it:
        raise HTTPException(404, "传承人不存在")
    db.delete(it)
    log_action(db, request, user, "delete_inheritor", f"删除传承人 {it.name}")
    db.commit()
    return ok(message="删除成功")
