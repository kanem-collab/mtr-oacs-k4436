"""Demo media uploads: POST /uploads/demo-media (multipart, files in the "media" field) and
POST /uploads/demo-media/import."""

import contextlib
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.formparsers import MultiPartException

from oacs.api.demo._http import Actor, BodyError, Store, error, js_json, read_body
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.js import get
from oacs.services.demo.uploads import MAX_FILE_BYTES, MAX_FILES, IncomingFile, Uploads

router = APIRouter(dependencies=[require_permission(Permission.DATA_IMPORT)])


def get_uploads(request: Request) -> Uploads:
    uploads: Uploads = request.app.state.demo_uploads
    return uploads


UploadBatches = Annotated[Uploads, Depends(get_uploads)]


@router.post("/uploads/demo-media")
async def stage_uploads(
    request: Request, store: Store, uploads: UploadBatches, actor: Actor
) -> Response:
    """Stage video and image files (form field ``media``, up to 80 files of 2 GiB each) and
    propose how they pair into events."""
    files: list[UploadFile] = []
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type == "multipart/form-data":
        try:
            form = await request.form(max_files=MAX_FILES, max_fields=1000)
        except (MultiPartException, HTTPException) as exc:
            detail = exc.detail if isinstance(exc, HTTPException) else exc.message
            # multer's messages; the Node server answered its errors with a 500.
            message = "Too many files" if "files" in str(detail).lower() else str(detail)
            return error(500, message)
        try:
            for key, value in form.multi_items():
                if not isinstance(value, UploadFile):
                    continue
                if key != "media":
                    return error(500, "Unexpected field")
                if (value.size or 0) > MAX_FILE_BYTES:
                    return error(500, "File too large")
                files.append(value)
            if not files:
                return error(400, "No media files uploaded")
            incoming = [
                IncomingFile(
                    filename=f.filename or "",
                    content_type=f.content_type or "application/octet-stream",
                    size=f.size or 0,
                    file=f.file,
                )
                for f in files
            ]
            try:
                batch = uploads.stage(incoming)
                await store.log(
                    {
                        "actor": actor,
                        "action": "stage_upload",
                        "detail": f"{len(batch['files'])} file(s) in {batch['batch_id']}",
                    }
                )
            except OSError as exc:
                return error(500, str(exc))
            return js_json(batch)
        finally:
            with contextlib.suppress(Exception):
                await form.close()
    return error(400, "No media files uploaded")


@router.post("/uploads/demo-media/import")
async def import_uploads(
    request: Request, store: Store, uploads: UploadBatches, actor: Actor
) -> Response:
    """Add the confirmed groups (``batch_id``, ``groups``) to the catalog as events."""
    try:
        body: Any = js.coalesce(await read_body(request), {})
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    batch_id = get(body, "batch_id")
    groups = get(body, "groups")
    if not js.truthy(batch_id) or not isinstance(groups, list):
        return error(400, "batch_id and groups[] are required")
    batch = uploads.get(batch_id)
    if batch is None:
        return error(404, "upload batch not found")
    try:
        records = uploads.catalog_records(batch, groups)
    except TypeError as exc:
        return error(500, str(exc))
    if not records:
        return error(400, "No importable groups")
    duplicates = [r["event_id"] for r in records if store.has_event(r["event_id"])]
    if duplicates:
        return error(409, f"Duplicate event id(s): {', '.join(duplicates)}")
    await store.add_catalog_records(records)
    await store.log(
        {
            "actor": actor,
            "action": "import_upload",
            "detail": f"{len(records)} event(s) from {js.to_string(batch_id)}",
        }
    )
    return js_json(
        {"ok": True, "imported": len(records), "event_ids": [r["event_id"] for r in records]}
    )
