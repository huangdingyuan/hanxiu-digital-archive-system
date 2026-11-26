"""数据模型：15 张表（MySQL 5.6 兼容：JSON 类字段用 TEXT 存储）"""
from datetime import datetime, date

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Date, Float, ForeignKey,
)
from .database import Base


class User(Base):
    __tablename__ = "user"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    real_name = Column(String(50), default="")
    role = Column(String(20), default="viewer")  # admin / editor / viewer
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class Inheritor(Base):
    __tablename__ = "inheritor"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, index=True)  # HX-CR-xxx
    name = Column(String(50), nullable=False)
    gender = Column(String(10), default="")
    lineage = Column(String(100), default="")  # 传承谱系
    title = Column(String(50), default="")  # 称号，如 省级代表性传承人
    bio = Column(Text, default="")
    photo_url = Column(String(255), default="")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class CraftProcess(Base):
    """工序档案"""
    __tablename__ = "craft_process"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, nullable=False, index=True)  # HX-GX-xxx
    name = Column(String(100), nullable=False)
    category = Column(String(20), default="")  # 准备/基础/过渡/点缀/装饰/收尾
    seq_order = Column(Integer, default=0)  # 十二道工序顺序
    sub_seq = Column(Integer, default=0)  # 同序号分支内的组内序号（0=非分支），展示为 9-1/9-2/9-3
    branch = Column(String(50), default="")  # 分支：通用/服饰/人物/双面绣
    est_hours = Column(Float, default=0)  # 累计工时（小时）
    description = Column(Text, default="")
    tools_materials = Column(Text, default="")  # 使用工具与材料
    operation_points = Column(Text, default="")  # 操作要领
    notes = Column(Text, default="")  # 注意事项
    recorder_id = Column(Integer, ForeignKey("inheritor.id"), nullable=True)
    status = Column(Integer, default=0)  # 0草稿 1待校验 2已校验
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class NeedleTechnique(Base):
    """针法档案"""
    __tablename__ = "needle_technique"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, nullable=False, index=True)  # HX-ZF-xxx
    name = Column(String(100), nullable=False)
    type = Column(String(50), default="")  # 针法类型
    stitch_desc = Column(Text, default="")  # 针法描述
    difficulty = Column(Integer, default=1)  # 1-5
    status = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class Pattern(Base):
    """纹样档案"""
    __tablename__ = "pattern"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, nullable=False, index=True)  # HX-WY-xxx
    name = Column(String(100), nullable=False)
    motif = Column(String(100), default="")  # 题材母题
    era = Column(String(50), default="")  # 时代
    size_spec = Column(String(100), default="")  # 尺寸规格
    color_scheme = Column(String(255), default="")  # 色彩体系
    image_url = Column(String(255), default="")
    status = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class MediaResource(Base):
    """多媒体资源"""
    __tablename__ = "media_resource"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(30), unique=True, index=True)  # HX-MT-xxx
    title = Column(String(200), nullable=False)
    media_type = Column(String(20), default="image")  # video/image/audio/oral
    filename = Column(String(255), default="")  # 存储文件名
    filesize = Column(Integer, default=0)
    duration = Column(Float, default=0)  # 秒
    resolution = Column(String(50), default="")
    device = Column(String(100), default="")
    shot_date = Column(Date, nullable=True)
    shot_place = Column(String(255), default="")   # ★ 新增：采集地点
    oral_text = Column(Text, default="")  # 口述完整文本（冗余，分句汇总后自动回填）
    tags = Column(Text, default="")  # 逗号分隔标签
    process_id = Column(Integer, ForeignKey("craft_process.id"), nullable=True)
    inheritor_id = Column(Integer, ForeignKey("inheritor.id"), nullable=True)  # ★ 新增
    uploader_id = Column(Integer, ForeignKey("user.id"), nullable=True)
    deleted = Column(Integer, default=0)  # ★ 新增：逻辑删除标记
    status = Column(Integer, default=0)  # 0待校验 1已校验
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class OralTranscript(Base):
    """口述转录分句（带时间戳）"""
    __tablename__ = "oral_transcript"
    id = Column(Integer, primary_key=True, autoincrement=True)
    media_id = Column(Integer, ForeignKey("media_resource.id"), nullable=False, index=True)
    seq = Column(Integer, default=0)          # 排序号
    start_sec = Column(Float, default=0)      # 起始秒
    end_sec = Column(Float, default=0)        # 结束秒
    text = Column(Text, default="")           # 分句文本
    created_at = Column(DateTime, default=datetime.now)


class ProcessNeedle(Base):
    """工序-针法关联"""
    __tablename__ = "process_needle"
    id = Column(Integer, primary_key=True, autoincrement=True)
    process_id = Column(Integer, ForeignKey("craft_process.id"), index=True)
    needle_id = Column(Integer, ForeignKey("needle_technique.id"), index=True)
    weight = Column(Integer, default=1)  # 使用强度/权重


class NeedlePattern(Base):
    """针法-纹样关联"""
    __tablename__ = "needle_pattern"
    id = Column(Integer, primary_key=True, autoincrement=True)
    needle_id = Column(Integer, ForeignKey("needle_technique.id"), index=True)
    pattern_id = Column(Integer, ForeignKey("pattern.id"), index=True)
    note = Column(String(255), default="")


class ProcessMedia(Base):
    """工序-多媒体关联"""
    __tablename__ = "process_media"
    id = Column(Integer, primary_key=True, autoincrement=True)
    process_id = Column(Integer, ForeignKey("craft_process.id"), index=True)
    media_id = Column(Integer, ForeignKey("media_resource.id"), index=True)
    sort = Column(Integer, default=0)


class ChatSession(Base):
    __tablename__ = "chat_session"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("user.id"), index=True)
    title = Column(String(100), default="新会话")
    created_at = Column(DateTime, default=datetime.now)
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ChatMessage(Base):
    __tablename__ = "chat_message"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("chat_session.id"), index=True)
    role = Column(String(20))  # user / assistant
    content = Column(Text, default="")
    citations = Column(Text, default="")  # JSON 字符串
    created_at = Column(DateTime, default=datetime.now)


class OperationLog(Base):
    __tablename__ = "operation_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=True)
    username = Column(String(50), default="")
    action = Column(String(100), default="")
    detail = Column(Text, default="")
    ip = Column(String(50), default="")
    created_at = Column(DateTime, default=datetime.now, index=True)


class KbChunk(Base):
    """RAG 知识库分块"""
    __tablename__ = "kb_chunk"
    id = Column(Integer, primary_key=True, autoincrement=True)
    source_type = Column(String(30), index=True)  # process/needle/pattern/inheritor/oral
    source_id = Column(Integer, index=True)
    source_code = Column(String(30), default="")  # 档案编号
    source_name = Column(String(100), default="")
    field_name = Column(String(50), default="")
    content = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.now)


class SystemConfig(Base):
    """系统设置（著录规范等）"""
    __tablename__ = "system_config"
    id = Column(Integer, primary_key=True, autoincrement=True)
    config_key = Column(String(50), unique=True, index=True)
    config_value = Column(Text, default="")
    description = Column(String(255), default="")
    updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
