# 这段代码在项目启动之前作为一次性的检测脚本，只运行一次，通过了项目就可以启动了
from __future__ import annotations

import logging

from sqlalchemy import text

from app.core.config import settings
from app.core.enums import Env

logger = logging.getLogger(__name__)


def _is_prod() -> bool:  # 是不是生产环境/上线了
    return settings.env in {Env.prod, Env.production}


async def run_startup_checks(app) -> None:
    prod = _is_prod()
    # JWT密钥检查，要求长度至少32位
    if not settings.jwt_secret or len(settings.jwt_secret) < 32:
        msg = "weak_jwt_secret"
        extra = {"min_len": 32, "env": str(settings.env)}
        if prod:    # 生产环境直接抛出异常，阻止启动
            raise RuntimeError(f"{msg}: {extra}")
        logger.warning(msg, extra=extra)    # 开发/测试环境只警告，允许启动
    # 防止不安全的CORS配置
    if settings.cors_allow_credentials and (settings.cors_allow_origins or "").strip() == "*":
        msg = "cors_invalid_credentials_with_wildcard_origin"
        extra = {"env": str(settings.env)}
        if prod:
            raise RuntimeError(f"{msg}: {extra}")
        logger.warning(msg, extra=extra)
    # redis连接测试
    await app.state.redis.ping()
    # SQL连接测试
    session_maker = app.state.db_session_maker
    async with session_maker() as session:
        await session.execute(text("SELECT 1"))
    # es连接测试
    ok = await app.state.es.ping()
    if not ok:
        raise RuntimeError("elasticsearch_ping_failed")
    # qdrant连接测试
    try:
        app.state.qdrant.get_collections()
    except Exception as e:
        raise RuntimeError("qdrant_ping_failed") from e


