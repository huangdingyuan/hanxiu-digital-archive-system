"""数据库连接与自动建库"""
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

from .config import settings

logger = logging.getLogger(__name__)


def _migrate(conn) -> None:
    """轻量迁移：为已存在的表补充新增列（MySQL 5.6 无 ADD COLUMN IF NOT EXISTS，需先查列）"""
    cols = {r[0] for r in conn.execute(text(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = :db AND TABLE_NAME = 'craft_process'"), {"db": settings.DB_NAME})}
    if cols and "sub_seq" not in cols:
        conn.execute(text("ALTER TABLE craft_process ADD COLUMN sub_seq INT NOT NULL DEFAULT 0"))
        conn.commit()
        logger.info("craft_process 已补充 sub_seq 列")
    # 工序著录元数据扩展（工具与材料 / 操作要领 / 注意事项）
    for col in ("tools_materials", "operation_points", "notes"):
        if cols and col not in cols:
            conn.execute(text(f"ALTER TABLE craft_process ADD COLUMN `{col}` TEXT"))
            conn.commit()
            logger.info("craft_process 已补充 %s 列", col)
            cols.add(col)


def ensure_database() -> None:
    """启动时自动创建数据库（utf8mb4）并执行轻量迁移"""
    server_engine = create_engine(settings.db_url, pool_pre_ping=True)
    with server_engine.connect() as conn:
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS `{settings.DB_NAME}` "
            "DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        ))
        conn.commit()
    server_engine.dispose()
    logger.info("数据库 %s 已就绪", settings.DB_NAME)
    engine = create_engine(settings.db_url_with_db, pool_pre_ping=True)
    with engine.connect() as conn:
        _migrate(conn)
    engine.dispose()


ensure_database()

engine = create_engine(
    settings.db_url_with_db,
    pool_pre_ping=True,
    pool_recycle=3600,
    echo=False,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
