"""汉绣工序数字档案与可视化展示平台 — 后端入口"""
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, engine, SessionLocal
from .response import fail
from .routers import archives, auth, media, processes, qa, stats, system
from . import seed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="汉绣工序数字档案与可视化展示平台", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """为所有响应添加安全响应头"""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

app.include_router(auth.router)
app.include_router(processes.router)
app.include_router(archives.router)
app.include_router(archives.pattern_router)
app.include_router(archives.inheritor_router)
app.include_router(media.router)
app.include_router(stats.router)
app.include_router(qa.router)
app.include_router(system.router)
app.include_router(system.user_router)

from pathlib import Path

upload_root = Path(settings.UPLOAD_DIR).resolve()
upload_root.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(upload_root)), name="uploads")


@app.exception_handler(HTTPException)
async def http_exc_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content=fail(str(exc.detail), code=exc.status_code),
    )


@app.exception_handler(Exception)
async def unhandled_exc_handler(request: Request, exc: Exception):
    logger.exception("未处理异常")
    return JSONResponse(
        status_code=500,
        content=fail("服务器内部错误", code=500),
    )


@app.on_event("startup")
def startup():
    # 自动建库 + 建表 + 种子数据 + 知识库加载
    from .database import ensure_database
    ensure_database()
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        seed.seed(db)
        system.seed_configs(db)
        seed.backfill_images(db)
    finally:
        db.close()
    from .rag import kb
    kb.load()
    if kb.status()["chunks"] == 0:
        result = kb.rebuild()
        logger.info("首次启动自动构建知识库：%s", result)
    # 后台预热 BGE 嵌入 + 重排模型：避免首个问题承担模型冷加载（几十秒）的延迟
    import threading

    def _preload_models():
        from .rag import embedding
        try:
            embedding.ensure_loaded()
            embedding.rerank("模型预热", ["预热文档"])
            logger.info("RAG 模型预热完成（嵌入 + 重排）")
        except Exception as e:  # noqa: BLE001
            logger.warning("RAG 模型预热失败：%s", e)

    threading.Thread(target=_preload_models, daemon=True).start()
    logger.info("后端启动完成")


@app.get("/")
def index():
    return {"name": "汉绣工序数字档案与可视化展示平台 API", "docs": "/docs"}


@app.get("/health")
def health():
    # 供 Docker 健康检查 / 负载均衡探活使用，不做鉴权
    return {"status": "ok"}
