
from __future__ import annotations

import re

_RE_SAFE = re.compile(r"[^A-Za-z0-9._-]+")

def _safe_name(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return "file"
    s = _RE_SAFE.sub("_", s)
    return s[:200] if len(s) > 200 else s


def asset_original_key(*, workspace_id: int, asset_id: int, filename: str) -> str:
    fn = _safe_name(filename)
    return f"ws/{int(workspace_id)}/assets/{int(asset_id)}/original/{fn}"