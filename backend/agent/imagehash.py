""""Vân tay ảnh" (perceptual hash) để nhận ra ảnh người dùng gửi chính là ảnh sản phẩm của shop.

pHash: thu ảnh về 32x32 xám -> biến đổi cosin (DCT) -> lấy 8x8 hệ số tần số thấp -> so với trung vị
-> 64 bit. Ảnh giống nhau (đổi kích thước, nén JPEG, chỉnh sáng nhẹ) cho khoảng cách Hamming nhỏ; ảnh khác
nhau ~32. Ảnh bị cắt viền/xoay làm khoảng cách tăng -> so thêm vài bản cắt viền của ảnh ứng viên.

Chỉ dùng Pillow + numpy (nhẹ, chạy được trên server gói miễn phí), không cần model AI.
"""
from __future__ import annotations

import io
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

HASH_SIZE = 8
IMG_SIZE = 32
CROPS = (0.0, 0.06, 0.10, 0.14)    # tỉ lệ cắt viền thử trên ảnh ứng viên (ảnh người dùng thường bị cắt bớt)


@lru_cache(maxsize=1)
def _dct_matrix(n: int = IMG_SIZE) -> np.ndarray:
    k = np.arange(n)
    m = np.cos(np.pi * (2 * k[None, :] + 1) * k[:, None] / (2 * n))
    m[0] *= 1 / np.sqrt(2)
    return m * np.sqrt(2 / n)


def phash(img: Image.Image) -> int:
    g = ImageOps.grayscale(img).resize((IMG_SIZE, IMG_SIZE), Image.Resampling.LANCZOS)
    a = np.asarray(g, dtype=np.float64)
    d = _dct_matrix()
    low = (d @ a @ d.T)[:HASH_SIZE, :HASH_SIZE].flatten()
    bits = low > np.median(low[1:])           # bỏ hệ số DC (độ sáng trung bình) khi lấy trung vị
    return int("".join("1" if b else "0" for b in bits), 2)


def distance(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def crop_margin(img: Image.Image, m: float) -> Image.Image:
    if m <= 0:
        return img
    w, h = img.size
    return img.crop((int(w * m), int(h * m), int(w * (1 - m)), int(h * (1 - m))))


def candidate_hashes(data: bytes) -> list[int]:
    """Hash của ảnh ứng viên ở vài mức cắt viền."""
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        return [phash(crop_margin(im, m)) for m in CROPS]


def query_hashes(data: bytes) -> list[int]:
    """Hash của ảnh người dùng: nguyên ảnh + 1 bản cắt viền nhẹ (phòng khi ảnh có thêm khung/nền)."""
    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("RGB")
        return [phash(im), phash(crop_margin(im, 0.06))]


def best_distance(q: list[int], c: list[int]) -> int:
    return min(distance(x, y) for x in q for y in c)
