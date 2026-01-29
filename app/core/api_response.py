# ok/no-store 等响应构造工具
from __future__ import annotations

from typing import Any
from pydantic import BaseModel
from app.core.api_schemas import Meta


# 这里返回dict而不是直接返回BaseModel，是为了让FastAPI用response_model时自行序列化
def ok(data: Any, meta: dict[str, Any] | Meta | None = None) -> dict:
    if meta is None:
        return {"data": data}

    if isinstance(meta, Meta):
        return {"data": data, "meta": meta.model_dump()}  # 使用model_dump()转成dict

    if isinstance(meta, BaseModel):
        return {"data": data, "meta": meta.model_dump()}

    # 如果都不是，把meta当成映射对象转dict
    return {"data": data, "meta": dict(meta)}




