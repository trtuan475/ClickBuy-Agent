"""Các tool mà LLM được gọi. Tool trả JSON gọn cho LLM, đồng thời giữ bản đầy đủ
trong `ProductRegistry` để UI hiển thị thẻ sản phẩm và để tool khác (so sánh) tra lại.

LLM chỉ thấy mã tham chiếu P1, P2... -> không tự bịa id/link.
"""
from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from agent.guard import MAX_NAME_LEN, MAX_SHOP_LEN, defuse
from agent.ranking import (PLAIN_ATTRS, brand_match, clean_brand, gender_conflict, is_patterned,
                           normalize_gender, score_products, title_genders, type_conflict)
from agent.sizechart import clean_rows, evaluate
from agent.sizing import SIZE_ORDER, advise, size_summary, user_genders
from agent.visual import mark_same_image
from providers.base import ProductSearchProvider, SearchQuery

MAX_QUERY_ATTRS = 2
MAX_ALT_QUERIES = 2
PARALLEL_QUERIES = 3
BRAND_BONUS = 0.35
SAME_IMAGE_BONUS = 1.0
GENERIC_ATTRS = {"cổ tròn", "tay ngắn", "ngắn tay", "basic", "cơ bản", "thường ngày"}
log = logging.getLogger(__name__)
POOL_SIZE = 20       # số SP hợp ngân sách cần lấy trước khi xếp hạng (1 trang API; thiếu mới lấy thêm)
SORTS = ["relevance", "units_sold", "price", "price_desc"]

TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": (
                "Tìm sản phẩm thật trên TikTok Shop theo loại sản phẩm, thuộc tính và ngân sách. "
                "Luôn gọi tool này trước khi giới thiệu bất kỳ sản phẩm nào."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "product_type": {"type": "string",
                                     "description": ("CHỈ danh từ loại sản phẩm, tiếng Việt có dấu, 1–3 từ: "
                                                     "'áo khoác', 'quần jean', 'váy'. Không đưa màu/dịp/chất liệu vào đây "
                                                     "(vd 'váy đen đi tiệc' -> product_type='váy', attributes=['đen','đi tiệc'])")},
                    "brand_text": {"type": "string",
                                   "description": ("Tên thương hiệu / logo / tên shop ĐỌC ĐƯỢC trong ảnh (trên sản phẩm, nhãn, "
                                                   "watermark của shop), giữ nguyên cách viết, vd 'GODMOTHER', 'Calem Club'. "
                                                   "Không ghi chữ chung như 'Free shipping', 'Sale', size. Bỏ trống nếu không thấy")},
                    "alt_queries": {"type": "array", "items": {"type": "string"}, "maxItems": 2,
                                    "description": ("1–2 cách gọi KHÁC cho cùng món đồ, theo kiểu người bán hay đặt tên SP "
                                                    "trên TikTok, vd ['áo phông basic oversize', 'áo cotton cổ tròn form rộng']. "
                                                    "Nên điền khi tìm bằng ảnh")},
                    "gender": {"type": "string", "enum": ["nam", "nữ", "unisex"],
                               "description": ("Đối tượng. Lấy từ câu hỏi; nếu có ẢNH người mặc thì suy ra từ người trong ảnh. "
                                               "Bỏ trống nếu không xác định được")},
                    "attributes": {"type": "array", "items": {"type": "string"},
                                   "description": ("Thuộc tính ĐẶC TRƯNG, tiếng Việt có dấu, quan trọng nhất trước: kiểu dáng "
                                                   "(phom rộng, oversize, croptop...), màu chính, chất liệu, họa tiết. KHÔNG ghi "
                                                   "thuộc tính mặc định của loại đồ (áo thun: cổ tròn, tay ngắn). Vd ['phom rộng', 'trắng']")},
                    "price_min": {"type": "integer", "description": "Giá thấp nhất (VND), nếu người dùng nêu"},
                    "price_max": {"type": "integer", "description": "Ngân sách tối đa (VND). '700k' = 700000"},
                    "sort": {"type": "string", "enum": SORTS,
                             "description": "relevance (mặc định), units_sold (bán chạy), price (rẻ nhất), price_desc"},
                    "limit": {"type": "integer", "description": "Số sản phẩm trả về, mặc định 6, tối đa 10"},
                    "exclude_shown": {"type": "boolean",
                                      "description": ("true khi người dùng xin THÊM / mẫu KHÁC cho cùng nhu cầu: bỏ qua mọi "
                                                      "sản phẩm đã đưa ra trong cuộc trò chuyện (P1, P2...) để chỉ trả về mẫu mới")},
                },
                "required": ["product_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_products",
            "description": "Lấy dữ liệu chi tiết của 2–4 sản phẩm đã tìm được (theo mã P1, P2...) để so sánh.",
            "parameters": {
                "type": "object",
                "properties": {"refs": {"type": "array", "items": {"type": "string"},
                                        "description": "Mã sản phẩm, vd ['P1', 'P3']"}},
                "required": ["refs"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "size_advice",
            "description": ("Gợi ý size cho 1 sản phẩm đã tìm được (mã P1, P2...) theo chiều cao, cân nặng người dùng. "
                            "Tính bằng code từ thông tin shop ghi trong tên SP (khoảng cân nặng, freesize, size, kiểu dáng). "
                            "Gọi khi người dùng hỏi mặc size gì."),
            "parameters": {
                "type": "object",
                "properties": {
                    "ref": {"type": "string", "description": "Mã sản phẩm, vd 'P7'"},
                    "height_cm": {"type": "integer",
                                  "description": ("Chiều cao (cm). '1m75' = 175. CHỈ điền khi người dùng nêu trong cuộc "
                                                  "trò chuyện; bỏ trống để tool dùng số đo người dùng đã lưu")},
                    "weight_kg": {"type": "integer",
                                  "description": "Cân nặng (kg). Bỏ trống để tool dùng số đo đã lưu"},
                    "gender": {"type": "string", "enum": ["nam", "nữ"],
                               "description": ("Người mặc là nam hay nữ — CHỈ điền khi người dùng đã nói rõ (vd 'tôi là nam', "
                                               "'mua cho bạn gái') hoặc đang tìm đồ nam/nữ. KHÔNG suy ra từ chiều cao/cân nặng. "
                                               "Không chắc -> bỏ trống, tool sẽ báo nếu cần hỏi")},
                },
                "required": ["ref"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "size_from_chart",
            "description": ("Tư vấn size theo BẢNG SIZE CỦA SHOP mà người dùng chụp màn hình gửi lên. Đọc bảng trong ảnh "
                            "thành các dòng (mỗi size 1 dòng, theo thứ tự trong bảng) rồi gọi tool này; code so với số đo "
                            "người dùng và trả size đề xuất + bảng các size mặc thế nào. Bảng đã gửi trước đó được nhớ theo "
                            "mã SP: hỏi lại thì chỉ cần ref, bỏ trống rows."),
            "parameters": {
                "type": "object",
                "properties": {
                    "ref": {"type": "string", "description": "Mã SP của bảng size (vd 'P3'), bỏ trống nếu không rõ"},
                    "chart_type": {"type": "string", "enum": ["body", "garment"],
                                   "description": ("body: bảng ghi số đo NGƯỜI MẶC (chiều cao, cân nặng, vòng ngực/eo/mông của "
                                                   "người). garment: bảng ghi số đo SẢN PHẨM (ngang ngực, ngang eo, dài áo...). Ảnh có CẢ "
                                                   "bảng số đo sản phẩm và bảng cân nặng/chiều cao theo size -> garment, gộp "
                                                   "weight_kg/height_cm vào cùng dòng của size đó")},
                    "rows": {"type": "array", "maxItems": 12, "items": {"type": "object", "properties": {
                        "size": {"type": "string", "description": "Tên size đúng như bảng: S, M, 27, 2XL..."},
                        "height_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}, "weight_kg": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2},
                        "chest_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}, "waist_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}, "hip_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2},
                        "chest_width_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}, "waist_width_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}, "hip_width_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2},
                        "length_cm": {"type": "array", "items": {"type": "number"}, "minItems": 1, "maxItems": 2}},
                        "required": ["size"]},
                        "description": ("Các dòng của bảng. Mỗi số đo là [min, max] hoặc [1 số]. Bảng chỉ ghi 1 phía: "
                                        "'dưới 66' -> [0, 66]; 'trên 80' -> [80, 999]. body: height_cm, "
                                        "weight_kg, chest_cm/waist_cm/hip_cm (vòng của người). garment: chest_width_cm/"
                                        "waist_width_cm/hip_width_cm là số đo NGANG (đo phẳng) — bảng ghi vòng thì chia 2; "
                                        "length_cm là dài. Chỉ ghi số thấy trong ảnh, không tự thêm")},
                    "height_cm": {"type": "integer", "description": "Chỉ điền nếu người dùng nêu trong chat"},
                    "weight_kg": {"type": "integer", "description": "Chỉ điền nếu người dùng nêu trong chat"},
                    "chest_cm": {"type": "integer", "description": "Vòng ngực người dùng nêu trong chat (nếu có)"},
                    "waist_cm": {"type": "integer", "description": "Vòng eo người dùng nêu trong chat (nếu có)"},
                    "hip_cm": {"type": "integer", "description": "Vòng mông người dùng nêu trong chat (nếu có)"},
                },
            },
        },
    },
]


@dataclass
class ProductRegistry:
    """Sản phẩm đã đưa cho LLM trong cuộc hội thoại, đánh mã P1, P2..."""
    by_ref: dict[str, dict] = field(default_factory=dict)
    _by_key: dict[tuple, str] = field(default_factory=dict)

    def add(self, p: dict) -> str:
        key = (p["platform"], p["item_id"])
        if key not in self._by_key:
            ref = f"P{len(self.by_ref) + 1}"
            self._by_key[key] = ref
        ref = self._by_key[key]
        self.by_ref[ref] = p
        return ref

    def shown_keys(self) -> set[tuple]:
        """(platform, item_id) của mọi SP đã đưa ra trong cuộc hội thoại."""
        return set(self._by_key)


def clean_product_type(product_type: str, attributes: list[str]) -> str:
    """LLM đôi khi nhét thuộc tính vào loại SP ('váy đen đi tiệc') -> bỏ phần trùng thuộc tính."""
    t = " ".join(product_type.split())
    for a in sorted(attributes, key=len, reverse=True):
        t = re.sub(rf"(?<!\w){re.escape(a)}(?!\w)", " ", t, flags=re.I)
    t = " ".join(t.split())
    return t or product_type.strip()


MIN_PER_PLATFORM = 2


def diversify(ranked: list[dict], limit: int, min_per_platform: int = MIN_PER_PLATFORM,
              eligible=lambda p: True) -> list[dict]:
    """Chọn `limit` SP theo thứ tự xếp hạng nhưng giữ tối thiểu `min_per_platform` chỗ cho mỗi sàn có SP
    phù hợp (nguồn không có lượt bán sẽ luôn bị đẩy xuống nếu chỉ xếp theo điểm).
    Chỉ SP `eligible` mới được giữ chỗ (vd phải khớp ≥1 thuộc tính: tránh hỏi "váy đen đi tiệc" mà được
    giữ chỗ cho "váy bầu" chỉ vì cùng loại). Thứ tự kết quả vẫn theo thứ tự xếp hạng ban đầu."""
    quota_ids = set()
    for plat in dict.fromkeys(p["platform"] for p in ranked):
        quota_ids |= {id(p) for p in [p for p in ranked if p["platform"] == plat and eligible(p)][:min_per_platform]}
    reserved = [p for p in ranked if id(p) in quota_ids][:limit]
    rest = [p for p in ranked if id(p) not in quota_ids][: limit - len(reserved)]
    picked = {id(p) for p in reserved + rest}
    return [p for p in ranked if id(p) in picked]


def fmt_vnd(v: int | None) -> str | None:
    return f"{v:,.0f}đ".replace(",", ".") if v else None


def product_brief(ref: str, p: dict, sanitize: bool = True) -> dict:
    """Bản gọn gửi cho LLM: không có URL (thẻ sản phẩm do code hiển thị -> LLM không thể chép sai link),
    bỏ trường rỗng để giảm token. Tên SP và tên shop là chữ của bên bán -> lọc câu giống lệnh trước khi đưa cho LLM."""
    hi = p.get("price_max")
    shop = p.get("shop_name")
    out = {
        "ref": ref,
        "platform": p["platform"],
        "name": defuse(p["name"], MAX_NAME_LEN) if sanitize else p["name"],
        "price": (f"{fmt_vnd(p['price'])} – {fmt_vnd(hi)}" if hi and hi != p["price"] else fmt_vnd(p["price"])),
        "discount_pct": p.get("discount_pct"),
        "sold": p.get("sold"),
        "shop": (defuse(shop, MAX_SHOP_LEN) if sanitize else shop) if shop else None,
        "attributes_in_title": p.get("_matched"),
        "attributes_not_in_title": p.get("_unmatched"),
        "same_image": True if p.get("_same_image") else None,
        "size_in_title": size_summary(p["name"]),
    }
    return {k: v for k, v in out.items() if v not in (None, [], "")}


class ToolBox:
    def __init__(self, providers: list[ProductSearchProvider], registry: ProductRegistry | None = None):
        self.providers = providers
        self.registry = registry or ProductRegistry()
        self.last_results: list[str] = []          # mã SP của lần tìm gần nhất (để UI hiển thị thẻ)
        self.query_image_hashes: list[int] = []    # vân tay ảnh người dùng gửi ở lượt hiện tại (nếu có)
        self.user_texts: list[str] = []            # các câu người dùng đã gõ (để kiểm tra giới tính LLM điền)
        self.profile: dict = {}                    # số đo người dùng đã lưu (height_cm, weight_kg, gender), theo request
        self.sanitize = True                       # lọc chữ của bên bán trước khi đưa cho LLM
        self._handlers: dict[str, Callable[..., dict]] = {
            "search_products": self.search_products,
            "compare_products": self.compare_products,
            "size_advice": self.size_advice,
            "size_from_chart": self.size_from_chart,
        }

    def call(self, name: str, arguments: str | dict) -> dict:
        handler = self._handlers.get(name)
        if not handler:
            return {"error": f"Tool không tồn tại: {name}"}
        try:
            args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
            return handler(**args)
        except TypeError as e:
            return {"error": f"Tham số không hợp lệ: {e}"}
        except Exception as e:  # lỗi API ngoài -> trả cho LLM để nó báo người dùng, không làm sập hội thoại
            return {"error": f"{type(e).__name__}: {e}"}

    def search_products(self, product_type: str, attributes: list[str] | None = None,
                        price_min: int | None = None, price_max: int | None = None,
                        sort: str = "relevance", limit: int = 6, gender: str | None = None,
                        brand_text: str | None = None, alt_queries: list[str] | None = None,
                        exclude_shown: bool = False) -> dict:
        attributes = [a.strip() for a in (attributes or []) if a and a.strip()]
        # LLM đôi khi vẫn để "nam"/"nữ" trong attributes -> tách ra thành gender
        gender = normalize_gender(gender)
        for a in list(attributes):
            if normalize_gender(a):
                gender = gender or normalize_gender(a)
                attributes.remove(a)
        # thuộc tính chung chung (áo thun nào cũng cổ tròn, tay ngắn) xuống cuối -> không chiếm chỗ trong từ khoá
        attributes.sort(key=lambda a: a.lower() in GENERIC_ATTRS)
        product_type = clean_product_type(product_type, attributes)
        # LLM hay gửi 0 (hoặc số âm) với nghĩa "không giới hạn" -> chuẩn hoá về None
        price_min = price_min if price_min and price_min > 0 else None
        price_max = price_max if price_max and price_max > 0 else None
        limit = max(1, min(int(limit or 6), 10))
        if sort not in SORTS:
            sort = "relevance"
        sort_key = None if sort == "relevance" else sort
        brand = clean_brand(brand_text)
        image_search = bool(self.query_image_hashes)

        # từ khoá chính: loại + giới tính + tối đa 2 thuộc tính đầu (quá nhiều từ -> API trả kết quả kém)
        gender_word = [gender] if gender in ("nam", "nữ") else []
        main_phrase = " ".join([product_type, *gender_word, *attributes[:MAX_QUERY_ATTRS]]).strip()
        alts = [q.strip() for q in (alt_queries or []) if q and q.strip() and q.strip().lower() != main_phrase.lower()]

        pool, errors, seen = [], [], set()
        # "tìm thêm": SP đã đưa ra coi như đã thấy -> không vào pool; lấy nhiều ứng viên hơn (thêm trang API)
        # để sau khi bỏ SP cũ vẫn còn đủ SP mới mà xếp hạng
        n_excluded = 0
        if exclude_shown:
            seen = self.registry.shown_keys()
            n_excluded = len(seen)
        pool_size = POOL_SIZE + n_excluded

        def fetch_one(provider, phrase: str, pages: int | None):
            q = SearchQuery(keywords=[phrase], price_min=price_min, price_max=price_max, sort=sort_key,
                            limit=pool_size, extra={"product_type": product_type, "attributes": attributes,
                                                    "max_pages": pages})
            try:  # fetch = chỉ gọi API (an toàn đa luồng); ghi DB làm 1 lần ở cuối
                return getattr(provider, "fetch", provider.search)(q), None
            except Exception as e:
                log.warning("provider %s lỗi: %s", provider.platform, e)
                return [], f"{provider.platform}: {e}"

        def run_all(jobs: list[tuple[str, int | None]]) -> list[dict]:
            """Chạy nhiều câu từ khoá SONG SONG (API cho ~2 lời gọi đồng thời, vượt thì tự thử lại)."""
            tasks = [(prov, ph, pg) for ph, pg in jobs for prov in self.providers]
            with ThreadPoolExecutor(max_workers=PARALLEL_QUERIES) as ex:
                outs = list(ex.map(lambda t: fetch_one(*t), tasks))
            added = []
            for found, err in outs:   # gộp theo đúng thứ tự câu từ khoá -> kết quả ổn định
                if err:
                    errors.append(err)
                for p in found:
                    if (p["platform"], p["item_id"]) not in seen:
                        seen.add((p["platform"], p["item_id"]))
                        pool.append(p)
                        added.append(p)
            return added

        # Đợt 1 (song song): "thương hiệu + loại" (nếu đọc được thương hiệu), từ khoá chính,
        # cách gọi khác (chỉ khi tìm bằng ảnh — người bán đặt tên SP rất khác nhau)
        jobs = ([(f"{brand} {product_type}", 1)] if brand else []) + [(main_phrase, None)]
        if image_search:
            jobs += [(a, 1) for a in alts[:MAX_ALT_QUERIES]]
        run_all(jobs)
        # Đợt 2: thương hiệu không khớp SP nào (thường là TÊN SHOP, không có trong tên SP) -> tìm riêng thương hiệu;
        # tìm bằng chữ mà còn ít kết quả -> thử cách gọi khác
        extra = []
        if brand and not any(brand_match(brand, p) for p in pool):
            extra.append((brand, 1))
        if (not image_search or exclude_shown) and len(pool) < limit * 2:
            extra += [(a, 1) for a in alts[:MAX_ALT_QUERIES]]
        if extra:
            run_all(extra)

        for provider in self.providers:  # lưu DB 1 lần (cache + lịch sử giá), trong luồng chính
            if hasattr(provider, "save"):
                provider.save([p for p in pool if p["platform"] == provider.platform])

        # tìm bằng ảnh: so vân tay ảnh người dùng với ảnh ứng viên -> nhận ra đúng SP
        n_same = mark_same_image(self.query_image_hashes, pool) if image_search else 0

        def anchored(p: dict) -> bool:
            """Trùng ảnh / trùng thương hiệu: tín hiệu mạnh hơn mọi suy đoán về loại đồ -> không bị lọc."""
            return bool(p.get("_same_image")) or brand_match(brand, p)

        # loại SP ghi rõ giới tính ngược lại / nhầm loại (váy liền vs chân váy)
        pool = [p for p in pool if anchored(p) or (not gender_conflict(p["name"], gender)
                                                    and not type_conflict(product_type, p["name"]))]
        # muốn "trơn" -> loại SP mà tên cho thấy có hình in / họa tiết
        if any(a.lower() in PLAIN_ATTRS for a in attributes):
            pool = [p for p in pool if anchored(p) or not is_patterned(p["name"])]
        ranked = score_products(pool, product_type, attributes, price_min, price_max, exempt=anchored)
        for p in ranked:
            if gender in ("nam", "nữ") and gender in title_genders(p["name"]):
                p["_score"] += 0.05
                p["_matched"] = [gender, *p["_matched"]]
            if brand_match(brand, p):
                p["_score"] += BRAND_BONUS
                p["_matched"] = [brand, *p["_matched"]]
            if p.get("_same_image"):
                p["_score"] += SAME_IMAGE_BONUS
        ranked.sort(key=lambda p: p["_score"], reverse=True)
        good = [p for p in ranked if p["_type_ok"]]
        if sort == "price":
            good.sort(key=lambda p: p["price"])
        elif sort == "price_desc":
            good.sort(key=lambda p: p["price"], reverse=True)
        elif sort == "units_sold":
            good.sort(key=lambda p: p.get("sold") or 0, reverse=True)
        chosen = diversify(good, limit, eligible=lambda p: bool(p["_matched"]) or not attributes)
        # Mã P1, P2... = thứ tự hiển thị trên UI: SP trùng ảnh người dùng gửi, rồi SP đúng thương hiệu được hỏi,
        # còn lại theo giá tăng dần (sort ở trên chỉ quyết định CHỌN sản phẩm nào).
        brand_l = (brand or "").casefold()
        chosen.sort(key=lambda p: (not p.get("_same_image"),
                                   not (brand_l and brand_l in p["name"].casefold()), p["price"]))

        refs = [self.registry.add(p) for p in chosen]
        self.last_results = refs
        result = {
            "query": {"product_type": product_type, "gender": gender, "attributes": attributes, "brand_text": brand,
                      "price_min": price_min, "price_max": price_max, "sort": sort},
            "found": len(chosen),
            **({"excluded_already_shown": n_excluded} if exclude_shown else {}),
            "candidates_checked": len(pool),
            "same_image_found": n_same,
            "products": [product_brief(r, self.registry.by_ref[r], self.sanitize) for r in refs],
            "note": ("Dữ liệu thời gian thực từ TikTok Shop, có lượt bán. Không có số sao/review. "
                     "Thuộc tính trong attributes_not_in_title (thường là màu) chưa ghi trong tên "
                     "sản phẩm, có thể nằm trong phân loại — người dùng cần kiểm tra tại link. "
                     "same_image=true: ảnh SP trùng khớp ảnh người dùng gửi (gần như chắc chắn cùng sản phẩm)."),
        }
        if errors:
            result["errors"] = errors
        return result

    def size_advice(self, ref: str, height_cm: int | None = None, weight_kg: int | None = None,
                    gender: str | None = None) -> dict:
        p = self.registry.by_ref.get(ref.strip().strip("[]").upper())
        if p is None:
            return {"error": f"Không có sản phẩm {ref} trong cuộc trò chuyện này"}
        if p.get("_size_chart"):   # người dùng đã gửi bảng size của shop -> dùng bảng đó
            return self.size_from_chart(ref, height_cm=height_cm, weight_kg=weight_kg)
        # số đo: người dùng nêu trong chat (LLM truyền vào) > số đo đã lưu trong hồ sơ
        saved = self.profile or {}
        source = "chat"
        if not height_cm or not weight_kg:
            if not (saved.get("height_cm") and saved.get("weight_kg")):
                return {"error": "Chưa biết chiều cao/cân nặng của người dùng", "need_measurements": True,
                        "answer_rule": "Hỏi người dùng 1 câu ngắn chiều cao và cân nặng, chưa nêu size."}
            height_cm, weight_kg = height_cm or saved["height_cm"], weight_kg or saved["weight_kg"]
            source = "saved"
        if not (100 <= int(height_cm) <= 220 and 20 <= int(weight_kg) <= 200):
            return {"error": "Chiều cao (100–220cm) hoặc cân nặng (20–200kg) không hợp lệ"}
        # LLM hay tự đoán giới tính (vd 175cm -> "nam") dù người dùng chưa nói. Bảng nam/nữ lệch nhau tới 2 size,
        # nên chỉ nhận giới tính người dùng đã nhắc tới trong chat, hoặc giới tính đã lưu trong hồ sơ.
        said = user_genders(self.user_texts)
        if not said and saved.get("gender") in ("nam", "nữ"):
            said = {saved["gender"]}
        gender = normalize_gender(gender)
        if gender not in said:
            gender = next(iter(said)) if len(said) == 1 else None
        name = defuse(p["name"], MAX_NAME_LEN) if self.sanitize else p["name"]
        out = {"ref": ref.strip().strip("[]").upper(), "name": name,
               "height_cm": int(height_cm), "weight_kg": int(weight_kg), "measurements_source": source,
               "source": "Bảng size chung + thông tin trong tên sản phẩm",
               **advise(p["name"], int(height_cm), int(weight_kg), gender)}
        self._lean(out, saved.get("fit_pref"))
        return out

    @staticmethod
    def _lean(out: dict, fit_pref: str | None) -> None:
        """Bảng size chung cho 2 size (vd chiều cao ra L, cân nặng ra M): người dùng thích mặc rộng/ôm thì đổi size đề
        xuất và size thay thế cho nhau khi cần."""
        rec, alt = out.get("recommended_size"), out.get("alternative_size")
        if not (rec in SIZE_ORDER and alt in SIZE_ORDER) or out.get("fit"):
            return
        want = ("up", "bạn thích mặc rộng") if fit_pref == "rộng" else \
               ("down", "bạn thích mặc ôm") if fit_pref == "ôm" else None
        if not want:
            return
        alt_bigger = SIZE_ORDER.index(alt) > SIZE_ORDER.index(rec)
        if (want[0] == "up") == alt_bigger:
            out["recommended_size"], out["alternative_size"] = alt, rec
        out.setdefault("reasons", []).append({"text": f"Chọn {out['recommended_size']} vì {want[1]}.",
                                              "source": "kiểu mặc bạn đã lưu"})

    def _measurements(self, **given) -> tuple[dict, str]:
        """Số đo người dùng nêu trong chat (model truyền vào) được ưu tiên, còn thiếu thì lấy từ số đo đã lưu."""
        saved = self.profile or {}
        out = {k: v for k, v in given.items() if v}
        source = "chat" if out else "saved"
        for k in ("height_cm", "weight_kg", "chest_cm", "waist_cm", "hip_cm"):
            if not out.get(k) and saved.get(k):
                out[k] = saved[k]
        return out, source

    def size_from_chart(self, ref: str | None = None, chart_type: str | None = None, rows: list | None = None,
                        height_cm: int | None = None, weight_kg: int | None = None, chest_cm: int | None = None,
                        waist_cm: int | None = None, hip_cm: int | None = None) -> dict:
        key = (ref or "").strip().strip("[]").upper()
        p = self.registry.by_ref.get(key) if key else None
        if ref and p is None and not rows:
            return {"error": f"Không có sản phẩm {ref} trong cuộc trò chuyện này"}
        unknown_ref = bool(ref) and p is None      # có ảnh bảng size nhưng mã SP không khớp -> vẫn tính theo bảng
        if unknown_ref:
            key = ""
        if rows:
            ctype = chart_type if chart_type in ("body", "garment") else "body"
            chart = {"type": ctype, "rows": clean_rows(rows, ctype)}
            if not chart["rows"]:
                return {"error": "Không đọc được dòng nào có số đo trong bảng size",
                        "answer_rule": "Nói chưa đọc rõ bảng size, nhờ người dùng chụp rõ hơn (thấy đủ cột size và số đo)."}
            if p is not None:
                p["_size_chart"] = chart
        elif p is not None and p.get("_size_chart"):
            chart = p["_size_chart"]
        else:
            return {"error": "Chưa có bảng size", "answer_rule": "Nhờ người dùng chụp màn hình bảng size của shop gửi lên."}

        user, source = self._measurements(height_cm=height_cm, weight_kg=weight_kg, chest_cm=chest_cm,
                                          waist_cm=waist_cm, hip_cm=hip_cm)
        result = evaluate([{k: tuple(v) if isinstance(v, list) else v for k, v in r.items()} for r in chart["rows"]],
                          chart["type"], user, (self.profile or {}).get("fit_pref"))
        name = (defuse(p["name"], MAX_NAME_LEN) if self.sanitize else p["name"]) if p else None
        out = {"ref": key or None, "name": name, "height_cm": user.get("height_cm"), "weight_kg": user.get("weight_kg"),
               "measurements_source": source, **result}
        if unknown_ref:
            out["note"] = f"Không thấy {ref} trong các sản phẩm đã tìm; tư vấn theo bảng size trong ảnh, không gắn với sản phẩm nào."
        return out

    def compare_products(self, refs: list[str]) -> dict:
        found = [r for r in refs if r in self.registry.by_ref]
        missing = [r for r in refs if r not in self.registry.by_ref]
        out = {"products": [product_brief(r, self.registry.by_ref[r], self.sanitize) for r in found]}
        if missing:
            out["missing"] = missing
        return out
