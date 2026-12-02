import asyncio
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from saleai.ai.errors import AIUnavailable, ImageInputError
from saleai.ai.ocr import MAX_IMAGE_BYTES
from saleai.body_deadline import BODY_TIMEOUT_DETAIL, UploadTimeout, upload_stream
from saleai.core.size_chart import SizeChartParseError
from saleai.schemas.shop import SizeChart
from saleai.services.ocr import read_size_chart
from saleai.services.ratelimit import rate_limit

router = APIRouter(prefix="/shop/ocr", dependencies=[Depends(rate_limit)])
MAX_BODY = MAX_IMAGE_BYTES + 64 * 1024
OCR_TIMEOUT = 15.0


class _TooLarge(MultiPartException):
    pass


class _ImageParser(MultiPartParser):
    spool_max_size = MAX_BODY + 1
    max_file_size = MAX_BODY + 1


async def _stream(request: Request) -> AsyncGenerator[bytes, None]:
    size = 0
    async for chunk in upload_stream(request):
        size += len(chunk)
        if size > MAX_BODY:
            raise _TooLarge("Ảnh không quá 5MB.")
        yield chunk


@router.post(
    "/size-chart",
    response_model=SizeChart,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["image", "measure_type"],
                        "properties": {
                            "image": {"type": "string", "format": "binary"},
                            "measure_type": {"type": "string", "enum": ["garment", "body"]},
                        },
                    }
                }
            },
        },
    },
)
async def size_chart(request: Request) -> SizeChart:
    if not request.app.state.settings.ocr_enabled:
        raise HTTPException(404, "Không tìm thấy chức năng.")
    if not request.headers.get("content-type", "").casefold().startswith("multipart/form-data"):
        raise HTTPException(422, "Hãy gửi ảnh và chọn loại số đo.")
    parser = _ImageParser(request.headers, _stream(request), max_files=1, max_fields=1, max_part_size=32)
    try:
        form = await parser.parse()
    except UploadTimeout:
        raise HTTPException(408, BODY_TIMEOUT_DETAIL, headers={"Connection": "close"}) from None
    except _TooLarge:
        raise HTTPException(413, "Ảnh không quá 5MB.") from None
    except (MultiPartException, ValueError):
        raise HTTPException(422, "Dữ liệu ảnh chưa hợp lệ.") from None
    try:
        image, measure_type = form.get("image"), form.get("measure_type")
        if not isinstance(image, UploadFile) or measure_type not in {"garment", "body"} or len(form) != 2:
            raise HTTPException(422, "Chọn ảnh và loại số đo garment hoặc body.")
        if image.size is None or image.size > MAX_IMAGE_BYTES:
            raise HTTPException(413, "Ảnh không quá 5MB.")
        data = await image.read(MAX_IMAGE_BYTES + 1)
        return await asyncio.wait_for(
            asyncio.to_thread(
                read_size_chart,
                data,
                image.content_type or "",
                measure_type,
                request.app.state.settings,
            ),
            OCR_TIMEOUT,
        )
    except TimeoutError:
        raise HTTPException(504, "Đọc ảnh quá lâu; hãy nhập bảng size thủ công.") from None
    except (ImageInputError, SizeChartParseError) as exc:
        raise HTTPException(422, str(exc)) from None
    except AIUnavailable as exc:
        raise HTTPException(502, str(exc)) from None
    finally:
        await form.close()
