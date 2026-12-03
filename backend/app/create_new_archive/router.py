import errno
import shutil
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from app.config import settings
from app.shared.database import get_db
from app.create_new_archive.create_archive import CreateArchive
from app.create_new_archive.upload import save_archive_upload
from app.shared.models import Archive

router = APIRouter()


class CreateArchiveRequest(BaseModel):
    name: str
    path: str
    ocr_enabled: bool = False


class UploadArchiveMetadata(BaseModel):
    name: str
    ocr_enabled: bool = False


def _to_response(archive: Archive, task_id: uuid.UUID) -> dict:
    status_map = {
        "pending": "ingested",
        "in_progress": "in_progress",
        "completed": "analysed",
        "failed": "failed",
    }
    return {
        "id": str(archive.id),
        "name": archive.name,
        "date": archive.created_at.date().isoformat() if archive.created_at else "",
        "files": archive.file_count,
        "status": status_map.get(archive.analysis_status, "ingested"),
        "completed_analysis_types": [],
        "tika_task_id": str(task_id),
        "progress": 0,
    }


@router.post("/api/archives", status_code=201)
async def create_archive(body: CreateArchiveRequest, db: AsyncSession = Depends(get_db)):
    result = await CreateArchive(db).execute(body.name, body.path, body.ocr_enabled)
    if isinstance(result, str):
        raise HTTPException(status_code=400, detail=result)
    archive, task_id = result
    return _to_response(archive, task_id)


@router.post("/api/archives/upload", status_code=201)
async def upload_archive(request: Request, db: AsyncSession = Depends(get_db)):
    root = settings.archive_root
    if root is None:
        raise HTTPException(status_code=404, detail="Browseruploads zijn niet beschikbaar.")
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "multipart/form-data":
        raise HTTPException(status_code=415, detail="De upload moet multipart/form-data gebruiken.")

    try:
        # All parts are files so Starlette can spool large parts to disk.
        async with request.form(max_files=10001, max_fields=0) as form:
            metadata_file = form.get("metadata")
            files = form.getlist("files")
            if (
                not isinstance(metadata_file, UploadFile)
                or not metadata_file.size
                or metadata_file.size > 4096
                or not files
                or any(not isinstance(file, UploadFile) for file in files)
                or len(form.multi_items()) != len(files) + 1
            ):
                raise HTTPException(status_code=400, detail="De bestandsselectie is ongeldig.")

            metadata = UploadArchiveMetadata.model_validate_json(await metadata_file.read())
            if not metadata.name.strip() or len(metadata.name.strip()) > 255:
                raise HTTPException(status_code=400, detail="Geef een archiefnaam van 1 tot 255 tekens op.")
            folder = await run_in_threadpool(save_archive_upload, root.resolve(), files)
    except ValidationError as error:
        raise HTTPException(status_code=400, detail="De uploadgegevens zijn ongeldig.") from error
    except UnicodeError as error:
        raise HTTPException(status_code=400, detail="Een bestand heeft een ongeldig mappad.") from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except OSError as error:
        if error.errno in (errno.ENOSPC, errno.EDQUOT):
            raise HTTPException(status_code=507, detail="Er is onvoldoende opslagruimte op de server.") from error
        raise

    try:
        result = await CreateArchive(db).execute(metadata.name, str(folder), metadata.ocr_enabled)
        if isinstance(result, str):
            raise HTTPException(status_code=400, detail=result)
    except Exception:
        await run_in_threadpool(shutil.rmtree, folder, ignore_errors=True)
        raise

    archive, task_id = result
    return _to_response(archive, task_id)
