"""Tạo bộ ảnh kiểm thử tìm-bằng-ảnh có ĐÁP ÁN từ sản phẩm TikTok Shop thật (qua AccessTrade).

  python -m evals.image_set            # tạo data/eval/image_set/{manifest.json, *.jpg}

Mỗi sản phẩm cho 2 biến thể ảnh:
  - original: ảnh chính của shop (main_image_url), như khi người dùng lưu ảnh từ TikTok rồi gửi lại.
  - photo:    mô phỏng ảnh người dùng tự có (chụp màn hình/chụp lại): cắt bớt viền, xoay nhẹ, đổi
              độ sáng, thu nhỏ, nén JPEG mạnh -> ảnh KHÔNG còn trùng byte với ảnh gốc.
Đáp án: item_id thật -> đo được "có tìm ra đúng sản phẩm trong top 6 không".

Lấy SP ở hạng 1, 6, 12 theo lượt bán của mỗi nhóm để bộ kiểm thử không chỉ gồm hàng bán chạy nhất.
Ảnh lưu trong data/ (đã gitignore) — chỉ dùng nội bộ để đánh giá, không công khai lại.
"""
from __future__ import annotations

import io
import json
import random
import time
from datetime import datetime, timezone

import httpx
from PIL import Image, ImageEnhance

from accesstrade.client import AccessTradeClient
from app.config import settings
from providers.accesstrade import normalize_feed

OUT_DIR = settings.path("data/eval/image_set")
# (từ khoá tìm, loại SP kỳ vọng, giới tính kỳ vọng)
GROUPS = [
    ("áo thun nam", "áo thun", "nam"),
    ("áo thun nữ", "áo thun", "nữ"),
    ("áo sơ mi nam", "áo sơ mi", "nam"),
    ("áo khoác nữ", "áo khoác", "nữ"),
    ("áo khoác nam", "áo khoác", "nam"),
    ("quần jean nữ", "quần jean", "nữ"),
    ("quần short nam", "quần short", "nam"),
    ("váy liền nữ", "váy", "nữ"),
    ("áo hoodie", "áo hoodie", None),
    ("chân váy", "chân váy", "nữ"),
]
RANKS = [0, 5, 11]   # hạng 1, 6, 12 theo lượt bán


def simulate_user_photo(img: Image.Image, rng: random.Random) -> Image.Image:
    w, h = img.size
    m = rng.uniform(0.06, 0.12)                                   # cắt viền 6–12% mỗi cạnh
    img = img.crop((int(w * m), int(h * m * 0.8), int(w * (1 - m)), int(h * (1 - m))))
    img = img.rotate(rng.uniform(-4, 4), expand=False, fillcolor=(240, 240, 240))
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.85, 1.15))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.9, 1.1))
    img.thumbnail((640, 640))
    return img


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client, http, rng = AccessTradeClient(), httpx.Client(timeout=30), random.Random(42)
    items, seen = [], set()
    for kw, ptype, gender in GROUPS:
        page = normalize_feed(client.tiktok_search([kw], sort="units_sold"), keyword=kw)
        time.sleep(1.2)
        for rank in RANKS:
            if rank >= len(page):
                continue
            p = page[rank]
            if p["item_id"] in seen or not p.get("image_url"):
                continue
            seen.add(p["item_id"])
            raw = http.get(p["image_url"]).content
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            files = {}
            for variant, im in (("original", img), ("photo", simulate_user_photo(img.copy(), rng))):
                path = OUT_DIR / f"{p['item_id']}_{variant}.jpg"
                im.save(path, "JPEG", quality=90 if variant == "original" else 70)
                files[variant] = path.name
            items.append({"item_id": p["item_id"], "name": p["name"], "price": p["price"], "sold": p["sold"],
                          "url": p["url"], "image_url": p["image_url"], "group_keyword": kw,
                          "expected_type": ptype, "expected_gender": gender, "rank_in_group": rank + 1,
                          "files": files})
            print(f"{len(items):>2}. [{kw}] #{rank + 1} {p['name'][:60]}")
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "source": "AccessTrade TikTok Shop feed",
                "variants": ["original", "photo"], "items": items}
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f"\nĐã tạo {len(items)} SP x 2 biến thể -> {OUT_DIR}")


if __name__ == "__main__":
    main()
