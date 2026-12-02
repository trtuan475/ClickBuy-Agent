"""So "vân tay ảnh" của người dùng với ảnh các SP ứng viên để nhận ra ĐÚNG sản phẩm trong ảnh.

Đo trên bộ kiểm thử (29 SP): cùng SP cho khoảng cách 0–10 (kể cả ảnh đã cắt/xoay/đổi sáng),
khác SP >= 16 -> ngưỡng 12: nhận đúng 29/29, nhận nhầm 0/812.

Ảnh ứng viên tải song song (ảnh nhỏ từ CDN của sàn), vân tay được cache theo URL ảnh.
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from agent.imagehash import best_distance, candidate_hashes

log = logging.getLogger(__name__)

SAME_IMAGE_MAX_DISTANCE = 12
MAX_CANDIDATES = 40
DOWNLOAD_TIMEOUT = 6.0
CACHE_TTL = 24 * 3600
_cache: dict[str, tuple[float, list[int] | None]] = {}
_http = httpx.Client(timeout=DOWNLOAD_TIMEOUT, follow_redirects=True)


def _hashes_for(url: str) -> list[int] | None:
    hit = _cache.get(url)
    if hit and time.monotonic() - hit[0] < CACHE_TTL:
        return hit[1]
    try:
        r = _http.get(url)
        r.raise_for_status()
        h = candidate_hashes(r.content)
    except Exception as e:  # ảnh lỗi/không tải được -> bỏ qua ứng viên này, không làm hỏng cả lượt tìm
        log.info("không tải được ảnh ứng viên %s: %s", url[:80], e)
        h = None
    if len(_cache) > 5000:
        _cache.clear()
    _cache[url] = (time.monotonic(), h)
    return h


def mark_same_image(query_hashes: list[int], products: list[dict]) -> int:
    """Gắn p['_image_distance'] và p['_same_image'] cho từng SP. Trả số SP trùng ảnh."""
    todo = [p for p in products if p.get("image_url")][:MAX_CANDIDATES]
    urls = list(dict.fromkeys(p["image_url"] for p in todo))
    with ThreadPoolExecutor(max_workers=8) as pool:
        hashes = dict(zip(urls, pool.map(_hashes_for, urls)))
    n = 0
    for p in todo:
        h = hashes.get(p["image_url"])
        if h is None:
            continue
        d = best_distance(query_hashes, h)
        p["_image_distance"] = d
        if d <= SAME_IMAGE_MAX_DISTANCE:
            p["_same_image"] = True
            n += 1
    return n
