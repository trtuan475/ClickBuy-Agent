"""Xếp hạng lại kết quả từ API (API khớp từ khoá lỏng).

Quan sát từ dữ liệu thật: màu sắc thường là *phân loại* trên trang sản phẩm, hiếm khi có trong tên
(chỉ 0–4/60 sản phẩm "áo khoác" có chữ "trắng"). Vì vậy:
  - loại sản phẩm (product_type, vd "áo khoác") là điều kiện chính,
  - thuộc tính (màu, chất liệu, kiểu dáng) chỉ cộng điểm, và được đánh dấu matched/unmatched
    để Agent nói rõ "màu chưa xác nhận trong tên sản phẩm".

điểm = 0.45·khớp tên + 0.25·phổ biến + 0.20·hợp ngân sách + 0.10·giảm giá
"""
from __future__ import annotations

import math
import re
import unicodedata

W_TEXT, W_POP, W_BUDGET, W_DISCOUNT = 0.45, 0.25, 0.20, 0.10
NEUTRAL_POP = 0.3
TYPE_SHARE = 0.6  # trong điểm khớp tên: 60% cho loại sản phẩm, 40% cho thuộc tính

SYNONYMS = {
    "trắng": ["white"], "đen": ["black"], "đỏ": ["red"], "hồng": ["pink"],
    "xanh": ["blue", "green", "navy"], "xanh dương": ["blue", "navy"], "xanh lá": ["green"],
    "vàng": ["yellow"], "nâu": ["brown"], "xám": ["grey", "gray", "ghi"], "be": ["beige"],
    "kem": ["cream"], "tím": ["purple"], "cam": ["orange"],
    "áo khoác": ["jacket", "khoác", "bomber", "blazer", "cardigan", "hoodie zip", "áo phao", "áo gió",
                 "áo chống nắng", "áo da"],
    "áo thun": ["t-shirt", "tshirt", "áo phông"], "quần jean": ["jeans", "quần bò", "denim"],
    "giày thể thao": ["sneaker", "sneakers"], "váy": ["đầm", "dress"], "đầm": ["váy", "dress"],
    "da": ["leather"], "nỉ": ["fleece"], "len": ["knit"],
    # kiểu dáng: tên SP hay viết "form", thậm chí sai chính tả "from"
    "phom rộng": ["form rộng", "from rộng", "dáng rộng", "oversize", "oversized", "boxy", "form boxy"],
    "dáng rộng": ["form rộng", "from rộng", "phom rộng", "oversize", "oversized", "boxy"],
    "oversize": ["oversized", "form rộng", "from rộng", "phom rộng", "dáng rộng"],
    "ôm body": ["body", "ôm", "slim fit", "form body", "dáng ôm"],
    "dáng suông": ["form suông", "ống suông", "suông"],
    "ống rộng": ["ống suông rộng", "wide leg", "culottes"],
    "croptop": ["crop top", "croptop", "lửng"],
    "áo hoodie": ["hoodie", "áo nỉ có mũ", "áo khoác nỉ có mũ"],
    "hoodie": ["áo hoodie", "áo nỉ có mũ"],
    # tên SP hay chèn "khoác" vào giữa: "Áo khoác phao", "áo khoác gió"
    "áo phao": ["áo khoác phao", "puffer", "pufer", "phao bông"],
    "áo gió": ["áo khoác gió", "windbreaker"],
    "trơn": ["trơn màu", "basic trơn", "plain"],
}


def strip_accents(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower()).replace("đ", "d")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def _has_accent(s: str) -> bool:
    return strip_accents(s) != s.lower()


def term_in(term: str, title: str) -> bool:
    """Khớp nguyên cụm từ (theo ranh giới từ), có xét từ đồng nghĩa.

    Từ có dấu so khớp trên chuỗi có dấu để tránh nhầm "trắng" với "thời trang";
    từ người dùng gõ không dấu thì so trên chuỗi đã bỏ dấu.
    """
    t = title.lower()
    for cand in [term.lower(), *SYNONYMS.get(term.lower(), [])]:
        # từ vựng đã biết (len, da, be, cam...) vốn không dấu -> so nguyên dạng để không khớp "lên", "đa"
        exact = _has_accent(cand) or cand in SYNONYMS
        hay, needle = (t, cand) if exact else (strip_accents(t), strip_accents(cand))
        if re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", hay):
            return True
    return False


def budget_fit(p: dict, price_min: int | None, price_max: int | None) -> float:
    if not price_max:
        return 1.0
    hi = p.get("price_max") or p["price"]
    # mọi phân loại đều trong ngân sách -> 1; chỉ phân loại rẻ nhất vừa -> 0.5 (dễ là phụ kiện/size nhỏ)
    return 1.0 if hi <= price_max else 0.5


def score_products(products: list[dict], product_type: str | None, attributes: list[str],
                   price_min: int | None = None, price_max: int | None = None,
                   exempt=lambda p: False) -> list[dict]:
    """Trả về list mới đã sắp xếp; mỗi sản phẩm có thêm `_score`, `_matched`, `_unmatched`."""
    if not products:
        return []
    max_sold = max((p.get("sold") or 0) for p in products)
    out = []
    for p in products:
        title = p["name"]
        # exempt: SP trùng ảnh / trùng thương hiệu -> không phạt "sai loại" (model có thể đoán loại khác tên SP)
        type_ok = term_in(product_type, title) if product_type and not exempt(p) else True
        matched = [a for a in attributes if term_in(a, title)]
        attr_ratio = len(matched) / len(attributes) if attributes else 1.0
        text = TYPE_SHARE * type_ok + (1 - TYPE_SHARE) * attr_ratio
        if p.get("sold") is None:
            pop = NEUTRAL_POP  # nguồn không có lượt bán -> không phạt cũng không thưởng
        else:
            pop = math.log1p(p["sold"]) / math.log1p(max_sold) if max_sold else 0.0
        disc = min((p.get("discount_pct") or 0) / 50, 1.0)
        score = (W_TEXT * text + W_POP * pop + W_BUDGET * budget_fit(p, price_min, price_max)
                 + W_DISCOUNT * disc)
        if product_type and not type_ok:
            score *= 0.3  # sai loại sản phẩm (vd hỏi áo khoác ra áo len) -> đẩy xuống cuối
        out.append({**p, "_score": round(score, 4), "_type_ok": type_ok,
                    "_matched": matched, "_unmatched": [a for a in attributes if a not in matched]})
    out.sort(key=lambda x: x["_score"], reverse=True)
    return out


# ---------- giới tính ----------
# Ảnh/câu hỏi đồ nam mà kết quả là "Áo thun NỮ ôm body" -> lệch hoàn toàn. Tên SP thường ghi rõ đối tượng,
# nên loại SP ghi giới tính NGƯỢC LẠI (trừ khi ghi cả 2 / unisex).
GENDERS = {"nam": ["nam", "men", "male", "boy"], "nữ": ["nữ", "women", "female", "girl", "lady"]}
UNISEX = ["unisex", "nam nữ", "nam/nữ", "nam & nữ", "nam và nữ", "cặp đôi", "couple"]
_NOT_GENDER = re.compile(r"việt\s*nam|miền\s*nam|nam\s*định|nam\s*bộ|hàn\s*quốc", re.I)  # "Việt Nam" không phải đồ nam


def normalize_gender(g: str | None) -> str | None:
    if not g:
        return None
    g = g.strip().lower()
    if g in ("nam", "male", "men", "man", "boy"):
        return "nam"
    if g in ("nữ", "nu", "female", "women", "woman", "girl"):
        return "nữ"
    if g in ("unisex", "nam nữ", "cả hai"):
        return "unisex"
    return None


def title_genders(title: str) -> set[str]:
    t = _NOT_GENDER.sub(" ", title)
    if any(term_in(u, t) for u in UNISEX):
        return {"nam", "nữ"}
    return {g for g, words in GENDERS.items() if any(term_in(w, t) for w in words)}


def gender_conflict(title: str, gender: str | None) -> bool:
    """True nếu tên SP chỉ dành cho giới tính khác với yêu cầu."""
    if gender not in ("nam", "nữ"):
        return False
    found = title_genders(title)
    return bool(found) and gender not in found


# ---------- thương hiệu / chữ đọc được trong ảnh ----------
# Chữ trên ảnh không phải thương hiệu (nhãn của sàn, khuyến mãi, size...)
BRAND_STOPWORDS = {"free shipping", "freeship", "tiktok", "tiktok shop", "shop", "sale", "mall", "new", "hot",
                   "best seller", "voucher", "flash sale", "s", "m", "l", "xl", "xxl", "size", "made in vietnam"}


def clean_brand(text: str | None) -> str | None:
    if not text:
        return None
    t = " ".join(text.replace("®", " ").replace("™", " ").split()).strip(" -_|.,")
    if len(t) < 2 or len(t) > 40 or t.lower() in BRAND_STOPWORDS:
        return None
    return t


def _squash(s: str) -> str:
    """'Calem.Club' / 'CALEM CLUB' / 'calemclub' -> 'calemclub' (bỏ dấu, ký tự không phải chữ/số)."""
    return re.sub(r"[^0-9a-z]", "", strip_accents(s))


def brand_match(brand: str | None, p: dict) -> bool:
    """Thương hiệu xuất hiện trong tên SP hoặc tên shop (không phân biệt hoa thường, dấu, khoảng trắng)."""
    if not brand:
        return False
    b = _squash(brand)
    return len(b) >= 3 and (b in _squash(p.get("name") or "") or b in _squash(p.get("shop_name") or ""))


# ---------- trơn / họa tiết ----------
PLAIN_ATTRS = {"trơn", "không họa tiết", "không hoạ tiết", "basic trơn", "plain", "trơn màu"}
PATTERN_WORDS = ["in hình", "in chữ", "in 3d", "in họa tiết", "hình in", "họa tiết", "hoạ tiết", "graphic",
                 "hoa văn", "kẻ sọc", "sọc", "caro", "kẻ ô", "loang", "tie dye", "chấm bi", "hoa nhí",
                 "in logo", "logo in", "artwork", "printed", "print"]


def is_patterned(title: str) -> bool:
    """Tên SP cho thấy có họa tiết/hình in. Tên ghi rõ 'trơn' thì coi là trơn (vd 'trơn, logo thêu nhỏ')."""
    if term_in("trơn", title):
        return False
    return any(term_in(w, title) for w in PATTERN_WORDS)


# ---------- nhầm loại: váy (liền thân) vs chân váy ----------
def _has_word(word: str, title: str) -> bool:
    """Khớp đúng cụm từ (có dấu), KHÔNG xét từ đồng nghĩa ("đầm" không được khớp "váy")."""
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", title.lower()) is not None


def type_conflict(product_type: str, title: str) -> bool:
    pt = product_type.lower().strip()
    if pt in ("váy", "đầm", "váy liền", "đầm liền", "váy liền thân"):
        # hỏi váy/đầm liền mà SP là chân váy (chỉ phần dưới) -> sai loại, trừ khi tên có cả "đầm"
        return _has_word("chân váy", title) and not _has_word("đầm", title)
    if pt == "chân váy":
        return not _has_word("chân váy", title)
    return False
