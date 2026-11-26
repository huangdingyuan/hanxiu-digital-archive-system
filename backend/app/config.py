"""应用配置：读取 .env"""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # 数据库
    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "hanxiu_archive"

    # JWT
    JWT_SECRET: str = "hanxiu-archive-jwt-secret-2026"
    JWT_EXPIRE_HOURS: int = 24

    # DeepSeek
    LLM_BASE_URL: str = "https://api.deepseek.com"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "deepseek-v4-flash"
    LLM_AUX_MODEL: str = "deepseek-chat"
    # 辅助小任务（查询改写/会话标题）模型：优先用非推理模型，快且直接输出正文

    # RAG
    RAG_TOP_K: int = 8
    # 最小语义相关度：无重排模型时按稠密相似度判断是否有依据
    RAG_MIN_SIM: float = 0.50
    # 重排相关度门限：交叉编码器分数低于该值视为无依据，触发明确拒答
    RAG_MIN_SCORE: float = 0.15
    EMBED_DIM: int = 512
    # 嵌入后端：auto（bge 可用则用，否则回退 legacy）/ bge / legacy
    RAG_EMBED_BACKEND: str = "auto"

    # 应用
    UPLOAD_DIR: str = "./uploads"
    MEDIA_MAX_MB: int = 500

    @property
    def db_url(self) -> str:
        """不带库名的连接（用于自动建库）"""
        return (
            f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/?charset=utf8mb4"
        )

    @property
    def db_url_with_db(self) -> str:
        return (
            f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?charset=utf8mb4"
        )


settings = Settings()
