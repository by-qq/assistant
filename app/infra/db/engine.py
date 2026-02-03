
from __future__ import annotations


from sqlalchemy.ext.asyncio import  AsyncEngine,create_async_engine

from app.core.config import settings


def create_engine() -> AsyncEngine:
    return create_async_engine(                 # 创建异步数据库引擎
        settings.database_url,
        pool_pre_ping=True,                     # 链接前验证连接是否有效
        pool_size=settings.db_pool_size,        # 连接池大小
        max_overflow=settings.db_max_overflow,  # 最大溢出连接数
        pool_recycle=settings.db_pool_recycle,  # 连接回收时间
        pool_timeout=settings.db_pool_timeout,  # 获取连接超时时间
    )


