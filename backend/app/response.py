"""统一响应体 {code, message, data}"""
from typing import Any


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": 0, "message": message, "data": data}


def fail(message: str, code: int = 1, data: Any = None) -> dict:
    return {"code": code, "message": message, "data": data}


def page(items: list, total: int, extra: dict | None = None) -> dict:
    data = {"items": items, "total": total}
    if extra:
        data.update(extra)
    return ok(data)
