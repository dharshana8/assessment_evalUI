from fastapi import HTTPException, UploadFile
from app.core.config import settings


async def read_upload(file: UploadFile) -> bytes:
    limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "Upload exceeds the configured size limit.")
    return data
