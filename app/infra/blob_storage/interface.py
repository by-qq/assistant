from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol     # 鸭子类型，隐式的接口作用


# @dataclass(frozen=True)
# class StoredObject:
#     key: str
#     size: int
#     content_type: str | None = None
#     etag: str | None = None
@dataclass(frozen=True)
class BlobObject:
    key: str
    size_bytes: int

class StorageBackend(Protocol):
    async def put_bytes(self, *, key: str, data: bytes, content_type: str | None = None) -> BlobObject: ...
    async def get_bytes(self, *, key: str) -> bytes: ...
    async def exists(self, *, key: str) -> bool: ...
    async def delete(self, *, key: str) -> None: ...