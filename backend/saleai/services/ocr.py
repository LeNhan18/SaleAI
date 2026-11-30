from typing import Literal

from saleai.ai import ocr
from saleai.config import Settings
from saleai.core.size_chart import parse
from saleai.schemas.shop import SizeChart


def read_size_chart(
    data: bytes, content_type: str, measure_type: Literal["garment", "body"], config: Settings
) -> SizeChart:
    image = ocr.decode_image(data, content_type)
    try:
        return parse(ocr.recognize(image, config), measure_type)
    finally:
        image.close()
