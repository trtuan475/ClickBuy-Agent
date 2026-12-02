"""Chuẩn bị ảnh người dùng gửi trước khi đưa cho LLM.

- Chỉ nhận JPEG / PNG / WebP (kiểm tra bằng nội dung file qua Pillow, không tin phần mở rộng/MIME khai báo).
- Giới hạn dung lượng và số điểm ảnh (chặn ảnh quá lớn / "bom giải nén").
- Thu nhỏ cạnh dài về MAX_SIDE và lưu lại JPEG: giảm token gửi LLM, đồng thời BỎ metadata
  (EXIF có thể chứa vị trí GPS, thiết bị... của người dùng).
"""
from __future__ import annotations

import base64
import binascii
import io
import re

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024        # ảnh gốc tối đa 8 MB
MAX_PIXELS = 40_000_000            # ~ 6300x6300
MAX_SIDE = 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
_DATA_URL = re.compile(r"^data:image/[a-zA-Z0-9.+-]+;base64,(?P<b64>.+)$", re.S)


class ImageError(ValueError):
    """Lỗi ảnh đầu vào — thông báo hiển thị được cho người dùng."""


def decode_data_url(data_url: str) -> bytes:
    m = _DATA_URL.match(data_url.strip())
    if not m:
        raise ImageError("Ảnh không đúng định dạng (cần data URL base64)")
    if len(m["b64"]) > MAX_BYTES * 4 // 3 + 16:
        raise ImageError("Ảnh quá lớn (tối đa 8 MB)")
    try:
        return base64.b64decode(m["b64"], validate=True)
    except (binascii.Error, ValueError):
        raise ImageError("Dữ liệu ảnh bị hỏng")


def prepare_image(data: bytes) -> str:
    """Kiểm tra + thu nhỏ + bỏ metadata. Trả data URL JPEG để gửi LLM."""
    if len(data) > MAX_BYTES:
        raise ImageError("Ảnh quá lớn (tối đa 8 MB)")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt, (w, h) = probe.format, probe.size
            if fmt not in ALLOWED_FORMATS:
                raise ImageError("Chỉ hỗ trợ ảnh JPG, PNG hoặc WebP")
            if w * h > MAX_PIXELS:
                raise ImageError("Ảnh có độ phân giải quá lớn")
            probe.verify()                      # phát hiện file hỏng/cắt cụt
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)  # xoay đúng chiều theo EXIF trước khi bỏ EXIF
            img = img.convert("RGB")            # bỏ kênh alpha, bảng màu...
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=85, optimize=True)   # không truyền exif -> metadata bị bỏ
    except ImageError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ImageError("Không đọc được ảnh (file hỏng hoặc không phải ảnh)")
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
