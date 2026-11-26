FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=300 \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HOME=/app/models/hf

WORKDIR /app

COPY requirements.txt .
# 使用国内 PyPI 镜像源，避免大依赖（PyTorch）下载超时
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY app ./app
COPY tests ./tests

EXPOSE 8000

# 启动时自动建库建表、种子数据、加载/构建知识库、后台预热 RAG 模型
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
