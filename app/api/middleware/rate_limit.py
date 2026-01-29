
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Request
from redis.exceptions import RedisError

from app.core.errors import raise_err
from app.infra.redis_client import get_redis
from app.api.middleware.real_ip import get_real_ip
from app.modules.audit.hook import record
from core.request_context import get_workspace_id

RL_REDIS_KEY_PREFIX = "rl"


@dataclass(frozen=True)
class RateLimitSpec:
    name: str
    limit: int
    window_seconds: int


def _key_fixed_window(name: str, workspace_id: int, identifier: str, window_seconds: int, now_ts: int) -> str:
    bucket = now_ts // int(window_seconds)
    return f"{RL_REDIS_KEY_PREFIX}:{name}:ws:{int(workspace_id)}:{identifier}:{bucket}"

def _norm_identifier(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return "unknown"
    return s.replace(" ", "_").replace("|", "_")

def _to_int(v: object) -> int | None:
    if v is None:
        return None
    if isinstance(v, (bytes, bytearray)):
        try:
            v = v.decode("utf-8")
        except UnicodeDecodeError:
            return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None

def _workspace_id_from_request(request: Request) -> int:
    wid = getattr(request.state, "workspace_id", None)
    if wid is None:
        wid = get_workspace_id()
    try:
        wid_i = int(wid) if wid is not None else 0
    except Exception:
        wid_i = 0
    return wid_i if wid_i > 0 else 0

def rate_limit_ip(spec: RateLimitSpec) -> Callable:
    async def _dep(request: Request, redis=Depends(get_redis)):
        ip = _norm_identifier(get_real_ip(request) or "unknown")
        wid = _workspace_id_from_request(request)
        now = int(time.time())

        k = _key_fixed_window(spec.name, wid, ip, int(spec.window_seconds), now)

        try:
            n_raw = await redis.incr(k)
        except RedisError:
            raise_err("error.internal", meta={"where": "rate_limit", "reason": "redis_incr_failed"})

        n = _to_int(n_raw)
        if n is None:
            raise_err("error.internal", meta={"where": "rate_limit", "reason": "bad_redis_incr"})

        if n == 1:
            ttl = int(spec.window_seconds)
            if ttl <= 0:
                raise_err("error.internal", meta={"where": "rate_limit", "reason": "bad_window_seconds"})
            try:
                await redis.expire(k, ttl)
            except RedisError:
                try:
                    await redis.delete(k)
                except RedisError:
                    raise_err("error.internal", meta={"where": "rate_limit", "reason": "redis_expire_failed"})

        if n > int(spec.limit):
            record(
                action="http.rate_limited",
                status="deny",
                http_status=429,
                meta={
                    "name": str(spec.name),
                    "limit": int(spec.limit),
                    "window_seconds": int(spec.window_seconds),
                    "ip": ip,
                    "workspace_id": int(wid),
                },
                error_code="error.rate_limited",
            )
            raise_err(
                "error.rate_limited",
                meta={
                    "name": str(spec.name),
                    "limit": int(spec.limit),
                    "window_seconds": int(spec.window_seconds),
                    "workspace_id": int(wid),
                },
            )

    return _dep

