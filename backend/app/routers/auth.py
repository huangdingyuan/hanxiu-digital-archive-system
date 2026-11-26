"""认证接口"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, OperationLog
from ..ratelimit import login_limiter
from ..response import ok
from ..schemas import LoginRequest, PasswordChange, UserOut
from ..security import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else ""
    if login_limiter.check_locked(ip):
        raise HTTPException(429, "登录尝试过于频繁，请 5 分钟后重试")
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(ip)
        raise HTTPException(401, "用户名或密码错误")
    login_limiter.clear(ip)
    db.add(OperationLog(
        user_id=user.id, username=user.username, action="login",
        detail="用户登录", ip=ip,
    ))
    db.commit()
    return ok({"token": create_token(user), "user": UserOut.model_validate(user)})


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return ok(UserOut.model_validate(user))


@router.put("/password")
def change_password(
    body: PasswordChange,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(400, "原密码错误")
    user.password_hash = hash_password(body.new_password)
    db.commit()
    return ok(message="密码已修改")
