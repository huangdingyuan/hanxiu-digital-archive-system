"""系统管理：用户 / 操作日志 / 系统设置"""
import os
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, UploadFile, File
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import User, OperationLog, SystemConfig, CraftProcess, NeedleTechnique, Pattern
from ..response import ok, page
from ..schemas import UserCreate, UserUpdate, ConfigIn
from ..security import get_current_user, hash_password, require_role
from ..utils import log_action
from ..upload_guard import IMAGE_TYPES, verify_upload

router = APIRouter(prefix="/api/system", tags=["system"])
user_router = APIRouter(prefix="/api/users", tags=["users"])


# ---------- 用户管理 ----------
@user_router.get("")
def list_users(
    page_no: int = Query(1, alias="page"), page_size: int = Query(10, alias="page_size"),
    db: Session = Depends(get_db), user: User = Depends(require_role("admin")),
):
    q = db.query(User)
    total = q.count()
    rows = q.order_by(User.id).offset((page_no - 1) * page_size).limit(page_size).all()
    return page([{
        "id": u.id, "username": u.username, "real_name": u.real_name,
        "role": u.role, "created_at": str(u.created_at or ""),
    } for u in rows], total)


@user_router.post("")
def create_user(body: UserCreate, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin")), request: Request = None):
    if body.role not in ("admin", "editor", "viewer"):
        raise HTTPException(400, "角色必须是 admin/editor/viewer")
    if db.query(User).filter(User.username == body.username).count():
        raise HTTPException(400, "用户名已存在")
    u = User(username=body.username, real_name=body.real_name, role=body.role,
             password_hash=hash_password(body.password))
    db.add(u)
    log_action(db, request, user, "create_user", f"新建用户 {u.username}")
    db.commit()
    return ok({"id": u.id, "username": u.username}, message="创建成功")


@user_router.put("/{uid}")
def update_user(uid: int, body: UserUpdate, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin")), request: Request = None):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    if body.real_name is not None:
        u.real_name = body.real_name
    if body.role is not None:
        if body.role not in ("admin", "editor", "viewer"):
            raise HTTPException(400, "角色必须是 admin/editor/viewer")
        u.role = body.role
    if body.password:
        u.password_hash = hash_password(body.password)
    log_action(db, request, user, "update_user", f"修改用户 {u.username}")
    db.commit()
    return ok(message="更新成功")


@user_router.delete("/{uid}")
def delete_user(uid: int, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin")), request: Request = None):
    if uid == user.id:
        raise HTTPException(400, "不能删除自己")
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "用户不存在")
    db.delete(u)
    log_action(db, request, user, "delete_user", f"删除用户 {u.username}")
    db.commit()
    return ok(message="删除成功")


# ---------- 操作日志 ----------
@router.get("/logs")
def list_logs(
    page_no: int = Query(1, alias="page"), page_size: int = Query(20, alias="page_size"),
    db: Session = Depends(get_db), user: User = Depends(require_role("admin")),
):
    q = db.query(OperationLog)
    total = q.count()
    rows = (q.order_by(OperationLog.id.desc())
             .offset((page_no - 1) * page_size).limit(page_size).all())
    return page([{
        "id": r.id, "username": r.username, "action": r.action,
        "detail": r.detail, "ip": r.ip, "created_at": str(r.created_at or ""),
    } for r in rows], total)


# ---------- 系统设置（著录规范） ----------
DEFAULT_SPECS = {
    "code_rule": "HX-GX-xxx 工序 | HX-ZF-xxx 针法 | HX-WY-xxx 纹样 | HX-CR-xxx 传承人 | HX-MT-xxx 多媒体",
    "process_categories": "准备,基础,过渡,点缀,装饰,收尾",
    "status_flow": "0草稿 → 1待校验 → 2已校验",
    "standard": "WH/T 99—2023《非物质文化遗产数字化保护 数字资源采集和著录》",
    "rag_topk": "4",
}


@router.get("/configs")
def get_configs(db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
    rows = db.query(SystemConfig).all()
    return ok({r.config_key: r.config_value for r in rows})


@router.put("/configs")
def save_config(body: ConfigIn, db: Session = Depends(get_db),
                user: User = Depends(require_role("admin")), request: Request = None):
    row = db.query(SystemConfig).filter(SystemConfig.config_key == body.config_key).first()
    if row:
        row.config_value = body.config_value
        row.description = body.description or row.description
    else:
        db.add(SystemConfig(config_key=body.config_key,
                            config_value=body.config_value,
                            description=body.description))
    log_action(db, request, user, "save_config", f"更新配置 {body.config_key}")
    db.commit()
    return ok(message="保存成功")


def seed_configs(db: Session) -> None:
    """首次启动写入默认著录规范"""
    for k, v in DEFAULT_SPECS.items():
        if not db.query(SystemConfig).filter(SystemConfig.config_key == k).count():
            db.add(SystemConfig(config_key=k, config_value=v))
    db.commit()


# ---------- 公开配置（无需认证，登录页/门户读取） ----------
PUBLIC_KEYS = {"site_title", "site_subtitle"}


@router.get("/public-config")
def get_public_config(db: Session = Depends(get_db)):
    rows = db.query(SystemConfig).filter(SystemConfig.config_key.in_(PUBLIC_KEYS)).all()
    data = {r.config_key: r.config_value or "" for r in rows}
    return ok(data)


# ---------- 通用图片上传（传承人照片 / 工序示意图 / 纹样图 等） ----------
UPLOAD_ROOT = Path(settings.UPLOAD_DIR).resolve()


@router.post("/upload-photo")
async def upload_photo(
    file: UploadFile = File(...),
    prefix: str = Form("photo"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    request: Request = None,
):
    """通用图片上传接口，任何已登录用户可用，不写 DB，仅落盘返回路径"""
    import secrets, time
    ext = os.path.splitext(file.filename or "")[1].lower()
    ALLOW = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
    if ext not in ALLOW:
        raise HTTPException(400, f"仅支持 {', '.join(ALLOW)} 格式")
    MAX_BYTES = 5 * 1024 * 1024
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

    # 魔数校验：文件头必须为图片白名单类型，防止伪装扩展名上传
    head = await file.read(32)
    if not verify_upload(head, IMAGE_TYPES):
        raise HTTPException(400, "文件内容与图片类型不符")

    safe_prefix = "".join(c for c in prefix if c.isalnum() or c in ("-", "_")) or "photo"
    safe_name = f"{safe_prefix}_{int(time.time())}_{secrets.token_hex(3)}{ext}"
    dest = UPLOAD_ROOT / safe_name

    size = 0
    with dest.open("wb") as out:
        out.write(head)
        size += len(head)
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_BYTES:
                dest.unlink(missing_ok=True)
                raise HTTPException(400, "图片超过 5MB 限制")
            out.write(chunk)

    log_action(db, request, user, "upload_photo", f"上传 {safe_prefix} 图片 {safe_name} ({size} bytes)")
    db.commit()
    return ok({
        "filename": safe_name,
        "url": f"/uploads/{safe_name}",
        "size": size,
    }, message="上传成功")

