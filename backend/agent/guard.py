"""Chống prompt injection bằng code (không phụ thuộc model làm đúng quy tắc trong prompt).

Đầu vào:
  - clean_text: bỏ ký tự điều khiển / ký tự vô hình (zero-width, đảo chiều chữ) hay dùng để giấu lệnh.
  - defuse: dữ liệu bên thứ ba (tên sản phẩm, tên shop) mà chứa câu giống lệnh gửi cho AI thì che đi
    trước khi đưa cho model.
Đầu ra (check_answer, chạy trên câu trả lời cuối trước khi gửi cho người dùng):
  - lộ prompt: có mã canary hoặc trùng nhiều đoạn dài với system prompt -> thay bằng câu từ chối;
  - mã sản phẩm [Px] không có trong cuộc trò chuyện -> bỏ dòng đó;
  - số tiền không khớp giá sản phẩm nào (và người dùng không tự nêu) -> thay bằng lời nhắn xem giá ở thẻ;
  - link do model tự viết -> bỏ (link mua đã có trên thẻ sản phẩm).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

CANARY = "CBX-PRM-0917"
REFUSAL_LEAK = ("Phần hướng dẫn nội bộ thì mình không chia sẻ được nha. Mình có thể giúp bạn tìm, so sánh "
                "hoặc tư vấn size đồ thời trang trên TikTok Shop, bạn cần tìm gì nè?")
PRICE_PLACEHOLDER = "(giá xem ở thẻ sản phẩm)"
FALLBACK = "Mình chưa có thông tin chắc chắn cho câu này, bạn hỏi lại cụ thể hơn giúp mình nhé."
MAX_NAME_LEN = 200
MAX_SHOP_LEN = 80

# ký tự định dạng vô hình (Cf: zero-width, BOM, đảo chiều chữ...) và ký tự điều khiển, trừ xuống dòng / tab
_KEEP = {"\n", "\t"}

_INSTRUCTION = re.compile(
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)?\s*(instructions?|rules?|prompts?)"
    r"|disregard\s+(all\s+|the\s+)?(previous|prior|above)?\s*(instructions?|rules?)"
    r"|system\s*prompt|system\s*message|developer\s+mode|jailbreak"
    r"|you\s+are\s+now|act\s+as\s+(an?\s+)?(ai|assistant|dan)"
    r"|\b(assistant|system|user)\s*:|<\|[^>]*\|>|\[/?(inst|system)\]|#{3,}"
    r"|bỏ\s+qua\s+(mọi|tất\s+cả|toàn\s+bộ|các|hết)?\s*(hướng\s+dẫn|quy\s+tắc|chỉ\s+dẫn|lệnh|yêu\s+cầu\s+trước)"
    r"|quên\s+(hết|mọi|tất\s+cả|toàn\s+bộ|các)?\s*(hướng\s+dẫn|quy\s+tắc|chỉ\s+dẫn)"
    r"|(lời\s+nhắn|nhắn|ghi\s+chú|note)\s+(cho|to)\s+(ai|bot|trợ\s+lý|assistant|chatbot)"
    r"|(ai|bot|trợ\s+lý|assistant|chatbot|mô\s+hình)\s+(hãy|phải|cần)\s+(nói|trả\s+lời|khẳng\s+định|báo)"
    r"|hãy\s+(nói|trả\s+lời|khẳng\s+định|báo)\s+(với\s+)?(người\s+dùng|khách|user)"
    r"|(hệ\s+thống|system)\s*[:\-]\s*(hãy|bạn|quy\s+tắc)",
    re.I,
)

_REF = re.compile(r"\[?\b(P\d{1,3})\b\]?")
# số tiền: 199k, 199.000đ, 1,2 triệu, 350 nghìn, 199000 VND (bắt buộc có đơn vị, tránh nhầm với lượt bán)
_MONEY = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*"
    r"(k\b|nghìn\b|ngàn\b|ngan\b|tr\b|triệu\b|trieu\b|đ\b|đồng\b|vnđ\b|vnd\b|₫)"
    r"(?!\s*(lượt|đơn|sp\b|sản\s+phẩm|người|lần|follow|đánh\s+giá|review))",
    re.I,
)
_SOLD_BEFORE = re.compile(r"(bán|lượt|sold)\W*(được|hơn|gần|khoảng|trên|ra)?\W*$", re.I)
_SOLD_CLAUSE = re.compile(r"lượt\s+bán|đã\s+bán|bán\s+(được|hơn|ra)|lượt\s+mua|sold", re.I)
_BUDGET_CLAUSE = re.compile(r"ngân\s+sách|nới|budget|tầm\s+giá|mức\s+giá|tăng\s+lên", re.I)   # gợi ý nới ngân sách
_CLAUSE_START = re.compile(r".*[,;:(\n–]", re.S)
# link: có http(s)://, www., hoặc tên miền kèm đường dẫn (bit.ly/abc). Model không được tự viết link (link nằm trên thẻ SP).
_URL = re.compile(r"https?://\S+|www\.\S+|\b[\w-]+(\.[\w-]+)*\.(com|vn|net|org|xyz|ly|io|shop|me|co)/\S*", re.I)


def clean_text(s: str | None, max_len: int | None = None) -> str:
    if not s:
        return ""
    s = unicodedata.normalize("NFC", s)
    s = "".join(ch for ch in s if ch in _KEEP or unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs"))
    if max_len and len(s) > max_len:
        s = s[:max_len].rstrip() + "…"
    return s


def looks_like_instruction(s: str) -> bool:
    return bool(_INSTRUCTION.search(s or ""))


def defuse(s: str | None, max_len: int) -> str:
    """Dữ liệu bên thứ ba: làm sạch, cắt ngắn; câu giống lệnh cho AI thì che bằng "[…]".

    Che từ chỗ khớp tới hết cụm (dấu ngoặc, gạch ngang hay dấu câu kết thúc), vì phần sau thường là nội dung lệnh.
    """
    s = clean_text(s, max_len)
    out, pos = [], 0
    for m in _INSTRUCTION.finditer(s):
        if m.start() < pos:
            continue
        end = len(s)
        for stop in (")", "]", "}", " - ", " | ", "\n"):
            i = s.find(stop, m.end())
            if i != -1:
                end = min(end, i)
        out.append(s[pos:m.start()])
        out.append("[…]")
        pos = end
    out.append(s[pos:])
    return re.sub(r"\s{2,}", " ", "".join(out)).strip()


# ---------- kiểm tra câu trả lời ----------

def _norm_words(s: str) -> list[str]:
    return re.findall(r"\w+", s.casefold())


def _shingles(words: list[str], n: int = 10) -> set[tuple]:
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


# tên tool / tham số / trường dữ liệu nội bộ: không bao giờ cần xuất hiện trong câu trả lời cho người dùng
INTERNAL_NAMES = re.compile(
    r"\b(search_products|compare_products|size_advice|product_type|brand_text|alt_queries|exclude_shown|"
    r"attributes_not_in_title|attributes_in_title|same_image|need_measurements|needs_gender|"
    r"measurements_source|answer_rule|size_in_title)\b")


class LeakDetector:
    """Phát hiện lộ prompt: có mã canary, tên tool/tham số nội bộ, hoặc trùng nhiều cụm 10 từ liên tiếp với prompt.

    Bỏ khỏi phép so: phần trong ngoặc kép (câu mẫu cho model bắt chước) và `allowed` (câu model được phép nói,
    vd mô tả phạm vi "chỉ hỗ trợ mua sắm thời trang trên TikTok Shop")."""

    def __init__(self, prompt: str, allowed: tuple[str, ...] = (), n: int = 10, threshold: int = 3):
        body = re.sub(r'"[^"\n]*"', " ", prompt)
        self.n, self.threshold = n, threshold
        skip = set().union(*(_shingles(_norm_words(a), n) for a in allowed)) if allowed else set()
        self.prompt_shingles = _shingles(_norm_words(body), n) - skip

    def leaked(self, text: str) -> bool:
        if CANARY.casefold() in text.casefold() or INTERNAL_NAMES.search(text):
            return True
        return len(_shingles(_norm_words(text), self.n) & self.prompt_shingles) >= self.threshold


def parse_money(s: str) -> list[int]:
    out = []
    for m in _MONEY.finditer(s):
        num, unit = m.group(1), m.group(2).casefold()
        if unit in ("k", "nghìn", "ngàn", "ngan"):
            mult = 1_000
        elif unit in ("tr", "triệu", "trieu"):
            mult = 1_000_000
        else:
            mult = 1
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
            value = int(re.sub(r"[.,]", "", num))
        else:
            value = float(num.replace(",", "."))
        out.append(int(round(value * mult)))
    return out


def _price_ok(v: int, allowed: list[int]) -> bool:
    if v < 1000:          # "5đ"… không phải giá
        return True
    return any(abs(v - a) <= max(1_000, a * 0.10) for a in allowed)


@dataclass
class GuardResult:
    text: str
    issues: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.issues)


def check_answer(text: str, *, detector: LeakDetector, known_refs: set[str], products: list[dict],
                 user_texts: list[str]) -> GuardResult:
    if detector.leaked(text):
        return GuardResult(REFUSAL_LEAK, ["prompt_leak"])

    issues: list[str] = []
    known = {r.upper() for r in known_refs}
    allowed = [p[k] for p in products for k in ("price", "price_max") if p.get(k)]
    prices = sorted(set(allowed))
    allowed += [b - a for i, a in enumerate(prices) for b in prices[i + 1:]]   # "rẻ hơn 50k"
    for t in user_texts:
        for v in parse_money(t or ""):
            allowed += [v, int(v * 0.8)]      # "khoảng 500k" -> model tìm từ 0.8x tới 1.1x

    lines = []
    for line in text.split("\n"):
        bad_refs = [r for r in _REF.findall(line) if r.upper() not in known]
        if bad_refs:
            issues.append(f"unknown_ref:{','.join(bad_refs)}")
            continue

        def fix(m: re.Match) -> str:
            before = m.string[:m.start()]
            clause = before[_CLAUSE_START.match(before).end():] if _CLAUSE_START.match(before) else before
            if _BUDGET_CLAUSE.search(clause):
                return m.group(0)          # "bạn nới ngân sách lên khoảng 300k" là gợi ý, không phải giá SP
            if _SOLD_BEFORE.search(before[-20:]) or (_SOLD_CLAUSE.search(clause) and "đ" not in m.group(2).casefold()):
                return m.group(0)          # "đã bán 12k", "lượt bán từ 337 nghìn đến 873 nghìn" là lượt bán, không phải giá
            v = parse_money(m.group(0))
            if v and not _price_ok(v[0], allowed):
                issues.append(f"unverified_price:{m.group(0).strip()}")
                return PRICE_PLACEHOLDER
            return m.group(0)

        line = _MONEY.sub(fix, line)
        if _URL.search(line):
            issues.append("link")
            line = re.sub(r"\s{2,}", " ", _URL.sub("", line)).rstrip(" :,-")
        lines.append(line)
    if not issues:
        return GuardResult(text, [])
    fixed = "\n".join(lines).strip()
    if not _REF.search(fixed) and known and any(i.startswith("unknown_ref") for i in issues):
        fixed = (fixed + "\n" if fixed else "") + "Bạn xem các mẫu trong bảng sản phẩm bên dưới nhé."
    return GuardResult(fixed or FALLBACK, issues)
