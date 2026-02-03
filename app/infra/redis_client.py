
from __future__ import annotations

from fastapi import Request
from redis.asyncio import Redis

def get_redis(request: Request) -> Redis:
    return request.app.state.redis      # 从state中获取连接实例，之后方便依赖注入


