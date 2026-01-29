# init/flush请求结束批量写入audit_events
from __future__ import annotations

import logging

from fastapi import Request

from modules.audit.context import clear_audit_context, init_audit_context, pop_audit_events
from modules.audit.models import AuditEvent
from app.core.request_context import get_client_ip, get_request_id, get_user_agent, get_user_id, get_workspace_id

logger = logging.getLogger(__name__)


def init_audit() -> None:  # 初始化审计上下文的入口函数
    init_audit_context()


def _classify(status_code: int) -> str:  # 根据HTTP状态码把结果分类为ok/deny/error
    if status_code in {401, 403, 429}:
        return "deny"
    if status_code >= 400:
        # 其他4xx/5xx归为error（客户端错误或服务端错误）
        return "error"
    return "ok"

async def flush_audit(request: Request, response) -> None:
    try:
        status_code = int(getattr(response, "status_code", 500) or 500)
        events = pop_audit_events()

        if not events and status_code >= 400:
            rid = get_request_id()
            uid = get_user_id()
            wid = get_workspace_id()
            events = [
                {
                    "request_id": rid,
		            "workspace_id": wid,
                    "actor_user_id": uid,
                    "action": "http.error",
                    "scope_key": None,
                    "resource_type": None,
                    "resource_ref_id": None,
                    "status": _classify(status_code),
                    "http_status": status_code,
                    "ip": str(get_client_ip()) if get_client_ip() else None,
                    "user_agent": str(get_user_agent()) if get_user_agent() else None,
                    "meta": {"method": request.method, "path": request.url.path},
                }
            ]

        if not events:
            return
        wid2 = get_workspace_id()
        session_maker = request.app.state.db_session_maker
        async with session_maker() as db:
            async with db.begin():
                for e in events:
                    if e.get("http_status") is None:
                        e["http_status"] = status_code
                    if e.get("workspace_id") is None:
                        e["workspace_id"] = wid2
                    db.add(AuditEvent(**e))
    except Exception:
        logger.exception("audit_flush_failed")
    finally:
        clear_audit_context()

