# 每个项目中都会出现，用于检测项目的健康程度，用于判断某个服务是否是正常的
# 这个代码是项目启动后，每隔一段时间或者利用外部工具来检测项目本身、中间件是否正常而使用的
from __future__ import annotations

from fastapi import APIRouter, Request
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.api_response import ok
from app.core.api_schemas import ApiResponse
from app.core.config import settings

router = APIRouter(tags=["system"])


@router.get("/healthz", response_model=ApiResponse[dict])
async def healthz():
    return ok({"ok": True})


@router.get("/readyz", response_model=ApiResponse[dict])
async def readyz(request: Request):
    db_ok = False
    redis_ok = False
    es_ok = False
    qdrant_ok = False

    try:
        session_maker = request.app.state.db_session_maker  # 从应用状态获取SQLAlchemy以异步的session工厂
        async with session_maker() as session:              # 创建异步数据库上下文管理器
            await session.execute(text("SELECT 1"))         # 使用原始SQL语句进行简单查询，用于检测数据库连接；SELECT 1是最简单的数据库探测语句，执行开销最小
        db_ok = True
    except (AttributeError, SQLAlchemyError):               # AttributeError是session_maker不存在错误，SQLAlchemyError表示所有SQLAlchemy相关错误的基类
        pass

    try:
        redis = request.app.state.redis                     # 获取redis客户端实例
        await redis.ping()                                  # redis中的ping会返回pong，用于检测redis是否正常返回
        redis_ok = True
    except (AttributeError, RedisError, TimeoutError, OSError): # RedisError: Redis客户端错误；TimeoutError: 连接超时；OSError: 操作系统级别的连接错误
        pass

    try:
        es = request.app.state.es       # 获取ES客户端
        es_ok = bool(await es.ping())   # es.ping()是ES的ping接口，返回布尔值
    except Exception:
        pass

    try:
        q = request.app.state.qdrant
        q.get_collections()
        qdrant_ok = True
    except Exception:
        pass

    ok_all = bool(db_ok and redis_ok and es_ok and qdrant_ok)
    return ok({"ok": ok_all, "deps": {"db": db_ok, "redis": redis_ok, "es": es_ok, "qdrant": qdrant_ok}})

@router.get("/version", response_model=ApiResponse[dict])
async def version():
    return ok({"app": settings.app_name, "env": settings.env})








