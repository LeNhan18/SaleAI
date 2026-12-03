from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from saleai.ai import stt
from saleai.ai.errors import AIUnavailable, AudioInputError, ServiceBusy
from saleai.body_deadline import BODY_TIMEOUT_DETAIL, UploadTimeout, upload_stream
from saleai.schemas.shop import TranscribeResponse
from saleai.services.ratelimit import rate_limit

router = APIRouter(prefix="/shop", dependencies=[Depends(rate_limit)])
MAX_BODY = stt.MAX_BYTES + 64 * 1024


class UploadTooLarge(MultiPartException):
    pass


class MemoryParser(MultiPartParser):
    # Luồng HTTP bị chặn trước ngưỡng này nên spool tuyệt đối không ghi đĩa.
    spool_max_size = MAX_BODY + 1
    max_file_size = MAX_BODY + 1  # Starlette cũ dùng tên này.


async def _bounded_stream(request: Request) -> AsyncGenerator[bytes, None]:
    received = 0
    async for chunk in upload_stream(request):
        received += len(chunk)
        if received > MAX_BODY:
            raise UploadTooLarge("Âm thanh không quá 10MB.")
        yield chunk


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe(request: Request) -> TranscribeResponse:
    if not request.headers.get("content-type", "").lower().startswith("multipart/form-data"):
        raise HTTPException(422, "Hãy gửi một tệp âm thanh.")
    parser = MemoryParser(request.headers, _bounded_stream(request), max_files=1, max_fields=0)
    try:
        form = await parser.parse()
    except UploadTimeout:
        raise HTTPException(408, BODY_TIMEOUT_DETAIL, headers={"Connection": "close"}) from None
    except UploadTooLarge:
        raise HTTPException(413, "Âm thanh không quá 10MB.") from None
    except (MultiPartException, ValueError):
        raise HTTPException(422, "Dữ liệu âm thanh chưa hợp lệ.") from None
    try:
        upload = form.get("audio")
        if not isinstance(upload, UploadFile) or len(form) != 1:
            raise HTTPException(422, "Hãy gửi một tệp âm thanh.")
        if upload.size is None or upload.size > stt.MAX_BYTES:
            raise HTTPException(413, "Âm thanh không quá 10MB.")
        audio = await upload.read(stt.MAX_BYTES + 1)
        return await run_in_threadpool(stt.transcribe, audio, upload.content_type or "", request.app.state.settings)
    except AudioInputError as exc:
        raise HTTPException(422, str(exc)) from None
    except ServiceBusy as exc:
        raise HTTPException(503, str(exc)) from None
    except AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
    finally:
        await form.close()
