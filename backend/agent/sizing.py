"""Gợi ý size từ dữ liệu có thật: thông tin shop ghi trong TÊN sản phẩm (feed AccessTrade không có bảng size).

Đo trên 4.512 SP TikTok (01/12/2026): ~9% tên có thông tin size (khoảng cân nặng, freesize, S/M/L...),
~43% có kiểu dáng (boxy, oversize, form rộng, ôm...). Vì vậy:
  1. Tên có khoảng cân nặng -> so trực tiếp với cân nặng người dùng (độ tin cậy CAO, dữ liệu của shop).
  2. Bảng size quần áo chung nam/nữ (REFERENCE_CHART, nguồn Shopee Blog) -> size theo chiều cao và cân nặng (TRUNG BÌNH).
  3. Kiểu dáng trong tên chọn giữa size theo chiều cao và theo cân nặng (form rộng -> size nhỏ hơn, form ôm -> lớn hơn).
  4. Không đủ dữ liệu (vd chưa biết giới tính mà 2 bảng khác nhau) -> hỏi lại / hướng dẫn xem bảng size tại link. Không đoán.
Mọi kết luận đều kèm nguồn ("shop ghi trong tên SP" / "bảng tham khảo chung" / "quy tắc kiểu dáng").
"""
from __future__ import annotations

import re

from agent.ranking import strip_accents, title_genders

SIZE_ORDER = ["XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL"]
_SIZE_ALIASES = {"2XL": "XXL", "XXXL": "3XL"}
_SIZE_TOKEN = re.compile(r"(?<!\w)(XS|S|M|L|XL|XXL|XXXL|2XL|3XL|4XL|5XL)(?!\w)")   # \w gồm cả chữ có dấu ("Lớn")
_TOK = r"XS|S|M|L|XL|XXL|XXXL|2XL|3XL|4XL|5XL"
# khoảng size "S-XL", "M - 2XL", "S đến XL", "SIZE S -> XL" = mọi size từ đầu tới cuối
_SIZE_RANGE = re.compile(rf"(?<!\w)({_TOK})\s*(?:->|→|-|–|‑|~|(?i:đến|tới|den|toi))\s*({_TOK})(?!\w)")
_SIZE_GAP = re.compile(r"^[\s,/|.\-–&]*$")       # giữa 2 size chỉ có dấu phân cách: "M L XL", "S/M", "M-L-XL"

# khoảng cân nặng, chạy trên tên đã bỏ dấu + chữ thường: "45-65kg", "(40-65)kg", "35kg den hon 100kg"
_KG_RANGE = re.compile(r"\(?\b(\d{1,3})\s*(?:kg)?\s*(?:-|–|~|den|toi)\s*(hon\s*)?(\d{2,3})\s*\)?\s*kg")
_KG_MAX = re.compile(r"(?:duoi|toi da|max|<)\s*(\d{2,3})\s*kg")
_KG_MIN = re.compile(r"(?:tren|tu|>)\s*(\d{2,3})\s*kg(?!\s*(?:-|–|~|den|toi))")
_FREESIZE = re.compile(r"free\s*size|one\s*size|1\s*size\b")
_BIGSIZE = re.compile(r"big\s*size|ngoai co")

FIT_WORDS = {
    "rộng": ["boxy", "oversize", "oversized", "form rong", "from rong", "dang rong", "phom rong", "baggy", "form suong",
             "dang suong"],
    "ôm": ["om body", "form om", "dang om", "slim fit", "slimfit", "skinny", "body fit", "form body"],
}

# Bảng size quần áo chung (theo chiều cao + cân nặng), nguồn: Shopee Blog "Bảng size quần áo: Hướng dẫn chọn size
# chuẩn cho nam và nữ" https://shopee.vn/blog/bang-size-quan-ao/ (truy cập 02/12/2026). None = không giới hạn.
# Dòng: (size, (cao_min, cao_max) cm, (cân_min, cân_max) kg)
REFERENCE_CHART: dict | None = {
    "source": "bảng size quần áo chung (Shopee Blog)",
    "url": "https://shopee.vn/blog/bang-size-quan-ao/",
    "nam": [("S", (160, 165), (50, 57)), ("M", (166, 172), (58, 65)), ("L", (173, 178), (66, 72)),
            ("XL", (179, 184), (73, 80)), ("XXL", (185, None), (81, None))],
    "nữ": [("XS", (150, 155), (40, 45)), ("S", (156, 160), (46, 50)), ("M", (161, 165), (51, 56)),
           ("L", (166, 170), (57, 62)), ("XL", (171, 175), (63, 68)), ("XXL", (176, None), (69, None))],
}

SRC_SHOP = "shop ghi trong tên sản phẩm"
SRC_FIT = "quy tắc chung theo kiểu dáng"
NEXT_STEP = "Đối chiếu bảng size của shop tại link sản phẩm, hoặc nhắn shop chiều cao/cân nặng để xác nhận."


def _norm_size(s: str) -> str:
    return _SIZE_ALIASES.get(s, s)


def parse_sizes(title: str) -> list[str]:
    """Danh sách size shop ghi: cần >= 2 size liền nhau ("Size M L XL", "S/M") hoặc "size X" -> tránh nhầm chữ M, L lẻ."""
    found: list[str] = []
    for m in _SIZE_RANGE.finditer(title):
        a, b = _norm_size(m.group(1)), _norm_size(m.group(2))
        i, j = SIZE_ORDER.index(a), SIZE_ORDER.index(b)
        if i < j:
            found.extend(SIZE_ORDER[i: j + 1])
            title = title[: m.start()] + " " * (m.end() - m.start()) + title[m.end():]   # đã xử lý -> che đi
    run: list[re.Match] = []

    def flush():
        if len(run) >= 2 or (run and re.search(r"size\s*$", title[: run[0].start()], re.I)):
            found.extend(_norm_size(m.group(1)) for m in run)

    for m in _SIZE_TOKEN.finditer(title):
        if run and not _SIZE_GAP.match(title[run[-1].end(): m.start()]):
            flush()
            run = []
        run.append(m)
    flush()
    return [s for s in SIZE_ORDER if s in set(found)]


def parse_weight_range(title: str) -> tuple[int | None, int | None] | None:
    t = strip_accents(title)
    m = _KG_RANGE.search(t)
    if m:
        lo, hi = int(m.group(1)), int(m.group(3))
        if 5 <= lo < hi <= 200:
            return lo, (None if m.group(2) else hi)   # "35kg đến HƠN 100kg" -> không giới hạn trên
    m = _KG_MAX.search(t)
    if m and 20 <= int(m.group(1)) <= 200:
        return None, int(m.group(1))
    m = _KG_MIN.search(t)
    if m and 20 <= int(m.group(1)) <= 200:
        return int(m.group(1)), None
    return None


def parse_fit(title: str) -> str | None:
    t = strip_accents(title)
    hits = {fit for fit, words in FIT_WORDS.items() if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", t) for w in words)}
    return hits.pop() if len(hits) == 1 else None    # vừa "rộng" vừa "ôm" -> không kết luận


def parse_size_info(title: str) -> dict:
    t = strip_accents(title)
    genders = title_genders(title)
    return {
        "weight_range": parse_weight_range(title),
        "sizes": parse_sizes(title),
        "freesize": bool(_FREESIZE.search(t)),
        "bigsize": bool(_BIGSIZE.search(t)),
        "fit": parse_fit(title),
        "for_gender": ("unisex" if genders == {"nam", "nữ"} else next(iter(genders)) if genders else None),
    }


def size_summary(title: str) -> str | None:
    """Tóm tắt ngắn thông tin size shop ghi trong tên (để LLM biết SP nào có dữ liệu size), vd '45–65kg; size M-XL'."""
    i = parse_size_info(title)
    parts = []
    if i["weight_range"]:
        parts.append(_fmt_range(i["weight_range"]))
    if i["freesize"]:
        parts.append("freesize")
    if i["sizes"]:
        parts.append("size " + ", ".join(i["sizes"]))
    if i["bigsize"]:
        parts.append("có big size")
    return "; ".join(parts) or None


_GENDER_HINTS = {"nam": ["con trai", "bạn trai", "chồng", "bố", "anh trai", "đàn ông"],
                 "nữ": ["con gái", "bạn gái", "vợ", "mẹ", "chị gái", "em gái", "phụ nữ"]}


def user_genders(texts: list[str]) -> set[str]:
    """Giới tính người dùng đã TỰ NHẮC tới trong các câu đã gõ ("tôi là nam", "mua cho bạn gái", "áo nữ")."""
    found: set[str] = set()
    for t in texts:
        found |= title_genders(t) if title_genders(t) != {"nam", "nữ"} else set()   # "unisex/nam nữ" không tính
        found |= {g for g, words in _GENDER_HINTS.items()
                  if any(re.search(rf"(?<!\w){w}(?!\w)", t.lower()) for w in words)}
    return found


def _fmt_range(r: tuple[int | None, int | None]) -> str:
    lo, hi = r
    if lo is None:
        return f"dưới {hi}kg"
    if hi is None:
        return f"từ {lo}kg trở lên"
    return f"{lo}–{hi}kg"

def _lookup(rows: list, value: int, col: int) -> str:
    """Size theo 1 chỉ số (col 1 = chiều cao, 2 = cân nặng); thấp hơn dòng đầu -> size nhỏ nhất, cao hơn -> lớn nhất."""
    for row in rows:
        lo, hi = row[col]
        if value <= (hi if hi is not None else 10_000) and (value >= lo or row is rows[0]):
            return row[0]
    return rows[-1][0]


def reference_size(gender: str | None, height_cm: int, weight_kg: int) -> tuple[str, str] | None:
    """(size theo chiều cao, size theo cân nặng) trong bảng chung; None nếu chưa có bảng / chưa biết giới tính."""
    if not REFERENCE_CHART or gender not in ("nam", "nữ"):
        return None
    rows = REFERENCE_CHART[gender]
    return _lookup(rows, height_cm, 1), _lookup(rows, weight_kg, 2)


def _shift(size: str, step: int) -> str | None:
    if size not in SIZE_ORDER:
        return None
    i = SIZE_ORDER.index(size) + step
    return SIZE_ORDER[i] if 0 <= i < len(SIZE_ORDER) else None


def _bigger(a: str, b: str) -> str:
    return max(a, b, key=SIZE_ORDER.index)


def _smaller(a: str, b: str) -> str:
    return min(a, b, key=SIZE_ORDER.index)


def advise(title: str, height_cm: int, weight_kg: int, gender: str | None = None) -> dict:
    """Gợi ý size cho 1 sản phẩm: dữ liệu shop (khoảng kg trong tên) > bảng size chung + kiểu dáng trong tên.
    Trả size gợi ý, size thay thế, độ tin cậy và lý do kèm nguồn."""
    info = parse_size_info(title)
    reasons: list[dict] = []
    recommended, alternative, confidence = None, None, "thấp"

    def say(text: str, source: str):
        reasons.append({"text": text, "source": source})

    # giới tính người mặc: người dùng nói > SP chỉ dành cho 1 giới
    who = gender if gender in ("nam", "nữ") else info["for_gender"] if info["for_gender"] in ("nam", "nữ") else None
    if gender in ("nam", "nữ") and info["for_gender"] in ("nam", "nữ") and info["for_gender"] != gender:
        say(f"Tên sản phẩm ghi dành cho {info['for_gender']}, phom có thể khác đồ {gender}.", SRC_SHOP)

    # 1) khoảng cân nặng shop ghi: bằng chứng mạnh nhất
    wr = info["weight_range"]
    outside = False
    if wr:
        lo, hi = wr
        inside = (lo is None or weight_kg >= lo) and (hi is None or weight_kg <= hi)
        rng = _fmt_range(wr)
        # 1 size cho cả khoảng (freesize, hoặc khoảng hẹp và không liệt kê nhiều size) -> trả lời được luôn
        single = info["freesize"] or (not info["sizes"] and lo is not None and hi is not None and hi - lo <= 30)
        if inside:
            if single:
                confidence = "cao"
                recommended = "Freesize" if info["freesize"] else "size duy nhất (theo khoảng cân nặng)"
                say(f"{weight_kg}kg nằm trong khoảng {rng} shop ghi cho sản phẩm.", SRC_SHOP)
                if hi is not None and hi - weight_kg <= 3:
                    say(f"Cân nặng sát giới hạn trên ({hi}kg) nên mặc sẽ vừa/ôm hơn so với mô tả.", SRC_SHOP)
            else:
                say(f"Shop có size cho khoảng {rng}, bao gồm {weight_kg}kg.", SRC_SHOP)
        else:
            confidence, outside = "cao", True
            say(f"{weight_kg}kg nằm NGOÀI khoảng {rng} shop ghi -> có thể không vừa.", SRC_SHOP)
    elif info["freesize"]:
        recommended = "Freesize"
        say("Shop ghi freesize (1 size) nhưng không ghi khoảng cân nặng phù hợp.", SRC_SHOP)

    # 2) bảng size chung + kiểu dáng: size theo chiều cao và theo cân nặng có thể lệch nhau (vd 175cm -> L, 64kg -> M)
    fit = info["fit"]
    needs_gender = False
    by_h = by_w = None
    if recommended is None and not outside:
        ref = reference_size(who, height_cm, weight_kg)
        if ref is None and REFERENCE_CHART:
            # chưa biết giới tính: 2 bảng cho cùng kết quả thì vẫn dùng được, khác nhau mới cần hỏi
            both = {reference_size(g, height_cm, weight_kg) for g in ("nam", "nữ")}
            ref = both.pop() if len(both) == 1 else None
            needs_gender = ref is None
        if ref:
            by_h, by_w = ref
            src = f"{REFERENCE_CHART['source']}: {REFERENCE_CHART['url']}"
            confidence = "cao" if confidence == "cao" else "trung bình"
            if by_h == by_w:
                recommended = by_h
                say(f"Theo bảng size chung, {height_cm}cm/{weight_kg}kg ứng với size {by_h}.", src)
                if fit == "ôm":
                    alternative = _shift(by_h, +1)
            else:
                say(f"Theo bảng size chung, chiều cao {height_cm}cm ứng với size {by_h}, "
                    f"cân nặng {weight_kg}kg ứng với size {by_w}.", src)
                small, big = _smaller(by_h, by_w), _bigger(by_h, by_w)
                if fit == "rộng":      # áo đã rộng sẵn -> size nhỏ hơn là đủ, size lớn sẽ thùng thình
                    recommended, alternative = small, big
                elif fit == "ôm":      # áo ôm -> size lớn hơn để không bị chật / ngắn
                    recommended, alternative = big, small
                else:                  # không rõ kiểu dáng: cân nặng quyết định độ rộng thân áo
                    recommended, alternative = by_w, by_h
            if fit == "rộng":
                say(f"Tên sản phẩm ghi form rộng/boxy/oversize nên chọn {recommended} là đủ rộng"
                    + (f"; size {alternative} sẽ rộng và dài hơn." if alternative else "."), SRC_SHOP)
            elif fit == "ôm":
                say(f"Tên sản phẩm ghi form ôm nên ưu tiên {recommended}"
                    + (f"; muốn ôm sát hơn có thể chọn {alternative}." if alternative and SIZE_ORDER.index(alternative)
                       < SIZE_ORDER.index(recommended) else
                       f"; muốn thoải mái có thể lên {alternative}." if alternative else "."), SRC_SHOP)
            elif alternative:
                say(f"Tên sản phẩm không ghi kiểu dáng: chọn {recommended} nếu thích vừa người, "
                    f"{alternative} nếu thích rộng/dài hơn.", SRC_FIT)

    # 3) size shop bán
    if info["sizes"]:
        say(f"Shop có các size: {', '.join(info['sizes'])}.", SRC_SHOP)
        if recommended in SIZE_ORDER and recommended not in info["sizes"]:
            say(f"Size {recommended} không nằm trong danh sách size shop ghi.", SRC_SHOP)
    if info["bigsize"]:
        say("Shop có big size.", SRC_SHOP)

    out = {
        "recommended_size": recommended,
        "alternative_size": alternative,
        "confidence": confidence,
        "chart_size_by_height": by_h,
        "chart_size_by_weight": by_w,
        "fit": fit,
        "reasons": reasons,
        "shop_size_info": {k: (_fmt_range(v) if k == "weight_range" and v else v) for k, v in info.items()
                           if v not in (None, [], False)},
        "next_step": NEXT_STEP,
    }
    if needs_gender:
        out["needs_gender"] = True
        out["answer_rule"] = ("Bảng size nam và nữ cho kết quả khác nhau: hỏi người dùng 1 câu ngắn là mặc đồ nam hay nữ, "
                              "chưa nêu size.")
    elif recommended is None:   # nhắc thẳng trong dữ liệu tool: LLM hay "tiện tay" đoán size
        out["answer_rule"] = ("Không đủ dữ liệu để gợi ý size: KHÔNG được nêu bất kỳ size cụ thể nào (S/M/L/XL...) "
                              "như một gợi ý. Chỉ nêu các thông tin trong reasons rồi hướng dẫn next_step.")
    return out
