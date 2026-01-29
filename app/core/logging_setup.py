# JSON日志格式化和全局的日志配置
from __future__ import annotations

import dataclasses
import json
import logging
from datetime import date, datetime
from logging.config import dictConfig
from typing import Any

from pydantic import BaseModel

from app.core.redaction import redact_obj
from app.core.request_context import get_request_id, get_user_id


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        rid = getattr(record, "request_id", None)
        uid = getattr(record, "user_id", None)

        if not rid:
            rid2 = get_request_id()
            if rid2:
                setattr(record, "request_id", rid2)

        if uid is None:
            uid2 = get_user_id()
            if uid2 is not None:
                setattr(record, "user_id", uid2)

        return True


_MAX_JSON_DEPTH = 6
_MAX_STR_LEN = 8192


def _safe_str(s: str) -> str:
    if not isinstance(s, str):
        s = str(s)
    if len(s) > _MAX_STR_LEN:   # 字符串过长就阶段
        return s[:_MAX_STR_LEN] + "...(truncated)"
    return s


def _bytes_to_text(b: bytes) -> str:
    try:
        return b.decode("utf-8")    # bytes解码成utf-8
    except UnicodeDecodeError:
        return _safe_str(repr(b))   # 解码失败旧用repr展示字节内容，并做长度限制


def _to_jsonable(obj: Any, *, _depth: int = 0) -> Any:
    if _depth > _MAX_JSON_DEPTH:
        # 超过最大深度直接返回占位符，避免递归太深
        return "...(max_depth)" # 用字符串说明到深度上限了

    if obj is None:
        return None
    if isinstance(obj, (bool, int, float)):
        return obj                      # JSON原生支持bool/int/float，所以直接返回
    if isinstance(obj, str):
        return _safe_str(obj)           #
    if isinstance(obj, (bytes, bytearray, memoryview)):
        return _bytes_to_text(bytes(obj))

    if isinstance(obj, (datetime, date)):
        return obj.isoformat()

    if isinstance(obj, BaseModel):
        try:
            return _to_jsonable(obj.model_dump(), _depth=_depth + 1)
            # Pydantic模型先转为dict，再继续递归处理里边的值
        except (TypeError, ValueError):
            return _safe_str(str(obj))      # model_dump失败就会退化成为字符串表示，避免formatter崩掉

    if dataclasses.is_dataclass(obj):       # 是不是数据类@dataclass
        try:    # 递归调自身
            return _to_jsonable(dataclasses.asdict(obj), _depth=_depth + 1)
        except (TypeError, ValueError):
            return _safe_str(str(obj))

    if isinstance(obj, dict):
        out: dict[str, Any] = {}

        for k, v in obj.items():
            kk = _safe_str(k)       # 确保输出dict的key都是字符串，并且value都可以JSON化
            out[kk] = _to_jsonable(v, _depth=_depth + 1)
        return out

    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(x, _depth=_depth + 1) for x in obj]
    if isinstance(obj, set):
        return [_to_jsonable(x, _depth=_depth + 1) for x in obj]

    if isinstance(obj, BaseException):
        return {"type": obj.__class__.__name__, "message": _safe_str(str(obj))}

    return _safe_str(str(obj))


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {     # 这里的pyload仅仅用来说明日志是什么内容
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }   # 基础的日志字段：级别，logger名称，日志内容

        rid = getattr(record, "request_id", None) or get_request_id()
        uid = getattr(record, "user_id", None)
        if uid is None:
            uid = get_user_id()

        if rid:
            payload["request_id"] = rid
        if uid is not None:
            payload["user_id"] = uid

        if record.exc_info:     # 若传进来的日志有异常，则将格式化后的异常文本放进去
            payload["exc_info"] = self.formatException(record.exc_info)

        for k, v in record.__dict__.items():
            if k in {
                "name",
                "msg",
                "args",
                "levelname",
                "levelno",
                "pathname",
                "filename",
                "modules",
                "exc_info",
                "exc_text",
                "stack_info",
                "lineno",
                "funcName",
                "created",
                "msecs",
                "relativeCreated",
                "thread",
                "threadName",
                "processName",
                "process",
            }:
                continue
            if k in payload:
                continue
            payload[k] = v

        safe_payload = _to_jsonable(payload)    # 对payload做JSON化
        safe_payload = redact_obj(safe_payload) # 对payload做脱敏

        try: # 输出JSON字符串，ensure_ascii=False表示允许输出中文等非ASCII字符
            return json.dumps(safe_payload, ensure_ascii=False)
        except (TypeError, ValueError, OverflowError):
            fallback = {
                "level": record.levelname.lower(),
                "logger": record.name,
                "message": _safe_str(record.getMessage()),
                "request_id": rid,
                "user_id": uid,
                "format_error": True,
            }   # 万一序列化失败，用最小可控字段兜底，并标记
            return json.dumps(redact_obj(_to_jsonable(fallback)), ensure_ascii=False)


def setup_logging(*, level: str = "INFO") -> None:
    level = (level or "INFO").upper()

    cfg = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "context": {"()": "app.core.logging_setup.ContextFilter"},
        },
        "formatters": {
            "json": {"()": "app.core.logging_setup.JsonFormatter"},
        },
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "formatter": "json",
                "filters": ["context"],
                "level": level,
            }
        },
        "root": {"handlers": ["stdout"], "level": level},
        "loggers": {
            "uvicorn": {"level": level},
            "uvicorn.error": {"level": level},
            "uvicorn.access": {"level": level, "propagate": False, "handlers": ["stdout"]},
            "access": {"level": level, "propagate": False, "handlers": ["stdout"]},
        },
    }

    dictConfig(cfg)

if __name__=="__main__":
    logging.warning(logging.WARNING,"Logging warn")