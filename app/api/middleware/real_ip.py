from __future__ import annotations

from fastapi import Request

def get_real_ip(request:Request) -> str | None:
    xff = request.headers.get("X-Forwarded-For")
    # X - Forwarded - For 是我经过的所有路由的列表，用,分割
    print(xff)
    if xff:
        parts = [p.strip() for p in xff.split(",") if p.strip()]
        if parts:
            return parts[0]     # 第0个IP为初始IP

    xri = request.headers.get("X-Real-Ip")
    if xri and xri.strip():
        return xri.strip()

    if request.client:
        return request.client.host
    return None
