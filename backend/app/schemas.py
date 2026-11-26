"""Pydantic v2 请求/响应模型"""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(ORMModel):
    id: int
    username: str
    real_name: str
    role: str


class UserCreate(BaseModel):
    username: str
    password: str
    real_name: str = ""
    role: str = "viewer"


class UserUpdate(BaseModel):
    real_name: str | None = None
    role: str | None = None
    password: str | None = None


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


class ProcessIn(BaseModel):
    name: str
    category: str = ""
    seq_order: int = 0
    branch: str = ""
    est_hours: float = 0
    description: str = ""
    tools_materials: str = ""
    operation_points: str = ""
    notes: str = ""
    recorder_id: int | None = None
    status: int = 0
    needle_ids: list[int] = []


class ProcessUpdate(BaseModel):
    """局部更新：仅提交的字段生效（exclude_unset），用于编辑保存与单独改状态"""
    name: str | None = None
    category: str | None = None
    seq_order: int | None = None
    branch: str | None = None
    est_hours: float | None = None
    description: str | None = None
    tools_materials: str | None = None
    operation_points: str | None = None
    notes: str | None = None
    recorder_id: int | None = None
    status: int | None = None
    needle_ids: list[int] | None = None


class ProcessStatusPatch(BaseModel):
    status: int  # 0草稿 1待校验 2已校验


class NeedleIn(BaseModel):
    name: str
    type: str = ""
    stitch_desc: str = ""
    difficulty: int = 1
    status: int = 0
    pattern_ids: list[int] = []


class PatternIn(BaseModel):
    name: str
    motif: str = ""
    era: str = ""
    size_spec: str = ""
    color_scheme: str = ""
    image_url: str = ""
    status: int = 0


class InheritorIn(BaseModel):
    name: str
    gender: str = ""
    lineage: str = ""
    title: str = ""
    bio: str = ""
    photo_url: str = ""


class MediaUpdate(BaseModel):
    title: str | None = None
    tags: str | None = None
    oral_text: str | None = None
    process_id: int | None = None
    status: int | None = None


class SessionCreate(BaseModel):
    title: str = "新会话"


class ConfigIn(BaseModel):
    config_key: str
    config_value: str = ""
    description: str = ""


class DataResponse(BaseModel):
    code: int = 0
    message: str = "success"
    data: Any = None
