# 任务建立（写入数据库）、上传文件、ingestion
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.response import ok_no_store
from app.core.api_schemas import ApiResponse
from app.core.errors import raise_err
from app.infra.db.deps import get_db
from app.infra.redis_client import get_redis
from app.infra.blob_storage.interface import StorageBackend
from app.modules.audit.hook import record
from app.modules.auth.models import User
from app.modules.authz.deps import permission_required
from app.modules.authz.scope_keys import scope_workspace
from app.modules.kb.deps import get_storage, get_workspace_id_or_400
from app.modules.kb.models import KBAsset
from app.modules.kb.schemas import AssetResp, CreateAssetReq, EnqueueIngestResp, UploadResp
from app.modules.kb.service import compute_upload_digest, create_asset, mark_uploaded
from app.modules.kb.storage_keys import asset_original_key
from app.modules.kb.consts import ASSET_STATUS_DELETED
from app.infra.celery.celery_app import celery_app


router = APIRouter(prefix="/kb", tags=["kb"])


def _ws_scope(request: Request) -> str:
    wid = getattr(request.state, "workspace_id", None)
    if wid is None:
        raise_err("error.http", http_status=400, message="workspace_id_required")
    return scope_workspace(int(wid))


KbWriter = permission_required("doc.write", "audio.write", "image.write", scope_builder=_ws_scope)


def _to_asset_resp(a: KBAsset) -> AssetResp:
    return AssetResp(
        id=int(a.id),
        workspace_id=int(a.workspace_id),
        project_id=int(a.project_id) if a.project_id is not None else None,
        created_by=int(a.created_by),
        filename=str(a.filename),
        title=str(a.title) if a.title is not None else None,
        mime_type=str(a.mime_type) if a.mime_type is not None else None,
        source_type=str(a.source_type) if a.source_type is not None else None,
        size_bytes=int(a.size_bytes) if a.size_bytes is not None else None,
        sha256=str(a.sha256) if a.sha256 is not None else None,
        storage_key=str(a.storage_key) if a.storage_key is not None else None,
        status=str(a.status),
        meta=dict(a.meta) if a.meta is not None else None,
        created_at=str(a.created_at),
        updated_at=str(a.updated_at),
    )

# 仅仅是创建资源，并不会进行真正的文件上传
@router.post("/assets", response_model=ApiResponse[AssetResp], status_code=201)
async def create_kb_asset(
    req: CreateAssetReq,
    response: Response,
    request: Request,
    me: User = Depends(KbWriter),
    db: AsyncSession = Depends(get_db),
):
    wid = get_workspace_id_or_400(request)
    a = await create_asset(
        db,
        workspace_id=int(wid),
        project_id=req.project_id,
        created_by=int(me.id),
        filename=req.filename,
        mime_type=req.mime_type,
        title=req.title,
        meta=req.meta,
    )
    record(
        action="kb.asset_create",
        status="ok",
        meta={"workspace_id": int(wid), "asset_id": int(a.id), "user_id": int(me.id)},
    )
    return ok_no_store(response, _to_asset_resp(a))

# 仅仅做文件上传并且将文件写入后的结果反馈回数据库
@router.post("/assets/{asset_id}/upload", response_model=ApiResponse[UploadResp])
async def upload_kb_asset(
    asset_id: int,
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    me: User = Depends(KbWriter),
    db: AsyncSession = Depends(get_db),
    storage: StorageBackend = Depends(get_storage),
):
    wid = get_workspace_id_or_400(request)

    a = (await db.execute(select(KBAsset).where(KBAsset.id == int(asset_id)))).scalar_one_or_none()
    if not a or int(a.workspace_id) != int(wid) or a.status == ASSET_STATUS_DELETED:
        raise_err("error.http", http_status=404, message="asset_not_found")

    data = await file.read()
    size_bytes, sha = await compute_upload_digest(data)

    key = asset_original_key(workspace_id=int(wid), asset_id=int(asset_id), filename=a.filename)
    await storage.put_bytes(key=key, data=data, content_type=str(file.content_type) if file.content_type else a.mime_type)

    a2 = await mark_uploaded(db, asset_id=int(asset_id), storage_key=key, size_bytes=int(size_bytes), sha256=str(sha))

    record(
        action="kb.asset_upload",
        status="ok",
        meta={"workspace_id": int(wid), "asset_id": int(asset_id), "size_bytes": int(size_bytes), "user_id": int(me.id)},
    )

    return ok_no_store(
        response,
        UploadResp(asset_id=int(a2.id), storage_key=str(key), size_bytes=int(size_bytes), sha256=str(sha)),
    )

# celery队列操作，交给MQ执行
@router.post("/assets/{asset_id}/ingest", response_model=ApiResponse[EnqueueIngestResp], status_code=202)
async def enqueue_ingest(
    asset_id: int,
    request: Request,
    response: Response,
    me: User = Depends(KbWriter),
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
):
    wid = get_workspace_id_or_400(request)

    a = (await db.execute(select(KBAsset).where(KBAsset.id == int(asset_id)))).scalar_one_or_none()
    if not a or int(a.workspace_id) != int(wid) or a.status == ASSET_STATUS_DELETED:
        raise_err("error.http", http_status=404, message="asset_not_found")
    if not a.storage_key:
        raise_err("error.http", http_status=409, message="asset_not_uploaded")

    celery_app.send_task("kb.ingest_asset", args=[int(asset_id)])

    record(
        action="kb.asset_ingest_enqueued",
        status="ok",
        meta={"workspace_id": int(wid), "asset_id": int(asset_id), "user_id": int(me.id)},
    )

    return ok_no_store(response, EnqueueIngestResp(asset_id=int(asset_id)))

