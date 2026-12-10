"""Tư vấn size theo BẢNG SIZE CỦA SHOP mà người dùng chụp màn hình gửi lên.

Model chỉ đọc bảng trong ảnh thành các dòng số liệu; việc so với số đo người dùng và chọn size do code làm
(kiểm tra được, không để model tự đoán size).

Hai loại bảng hay gặp trên TikTok Shop:
  - "body":    số đo NGƯỜI MẶC cho từng size, thường là khoảng ("1m55–1m62, 45–52kg: M"; "vòng eo 66–70: M").
               So trực tiếp: số đo nằm trong khoảng -> vừa; nhỏ hơn -> size rộng với bạn; lớn hơn -> chật.
  - "garment": số đo SẢN PHẨM ("ngang ngực 52cm, dài áo 70cm"). Ngang ngực/eo/mông đo phẳng -> nhân 2 ra vòng,
               rồi so với vòng người dùng: phần dư (độ cử động) quyết định ôm/vừa/rộng.

Kết quả gồm bảng "các size mặc thế nào" theo từng phần cơ thể, size đề xuất và size thay thế.
Hoà điểm giữa 2 size: theo kiểu mặc người dùng thích (ôm / rộng).
"""
from __future__ import annotations

import re

MAX_ROWS = 12
SOURCE = "Bảng size của shop (ảnh bạn gửi)"

# số đo người mặc: tên trường -> (nhãn, khoảng hợp lệ, sai lệch coi là "hơi")
BODY_DIMS = {
    "height_cm": ("Chiều cao", (100, 220), 2),
    "weight_kg": ("Cân nặng", (20, 200), 2),
    "chest_cm": ("Ngực", (50, 160), 2),
    "waist_cm": ("Eo", (40, 160), 2),
    "hip_cm": ("Mông", (50, 170), 2),
}
# bảng số đo sản phẩm có thể kèm khoảng cân nặng / chiều cao người mặc cho từng size
GARMENT_BODY_KEYS = ("height_cm", "weight_kg")
# số đo sản phẩm đo phẳng (ngang) -> vòng người dùng tương ứng
GARMENT_DIMS = {
    "chest_width_cm": ("Ngực", "chest_cm"),
    "waist_width_cm": ("Eo", "waist_cm"),
    "hip_width_cm": ("Mông", "hip_cm"),
}
# độ cử động (vòng sản phẩm - vòng người), cm. Quy ước gần đúng của ngành may, không phải số của shop:
# < 0 chật, 0–4 ôm sát, 4–14 vừa, 14–22 rộng, > 22 rất rộng (oversize)
EASE_LEVELS = [(0, "chật"), (4, "ôm"), (14, "vừa"), (22, "rộng")]
PENALTY = {"vừa": 0, "ôm": 1, "hơi chật": 1, "hơi rộng": 1, "hơi ngắn": 0.5, "hơi dài": 0.5,
           "rộng": 2, "ngắn": 1.5, "dài": 1.5, "chật": 3, "rất rộng": 3}
# bảng số đo sản phẩm: người thích mặc rộng/ôm thì mức "rộng"/"ôm" mới là đúng ý
PREF_PENALTY = {"rộng": {"rộng": 0, "vừa": 0.5}, "ôm": {"ôm": 0, "vừa": 0.5}}
LOOSE_OK = {"vừa", "hơi rộng", "hơi dài"}            # size lớn hơn chỉ bị rộng/dài một chút
TIGHT_OK = {"vừa", "ôm", "hơi chật", "hơi ngắn"}     # size nhỏ hơn chỉ bị ôm/ngắn một chút
WEIGHT = {"Chiều cao": 0.7, "Cân nặng": 1.0, "Ngực": 1.0, "Eo": 1.0, "Mông": 1.0}


_UPPER = re.compile(r"dưới|nhỏ hơn|tối đa|không quá|max|under|below|<|≤", re.I)
_LOWER = re.compile(r"trên|lớn hơn|tối thiểu|trở lên|min|over|above|>|≥", re.I)
OPEN_LOW, OPEN_HIGH = 0, 999      # mô tả tool: "dưới 66" -> [0, 66]; "trên 80" -> [80, 999]

Range = tuple[float | None, float | None]


def _range(v) -> Range | None:
    """[a, b] | a | {"min","max"} | "45-52" | "dưới 66" | "trên 80" -> (min, max).
    Bảng ghi 1 phía ("dưới 66kg") -> khoảng mở: (None, 66); "trên 80" -> (80, None)."""
    if v is None or v == "" or v == []:
        return None
    if isinstance(v, dict):
        v = [v.get("min"), v.get("max")]
    if isinstance(v, str):
        text = re.sub(r"(\d)\s*m\s*(\d{1,2})\b", r"\1.\2", v)        # "1m55" -> "1.55"
        nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", text)]
        if not nums:
            return None
        if len(nums) == 1 and _UPPER.search(text):
            return None, nums[0]
        if len(nums) == 1 and _LOWER.search(text):
            return nums[0], None
        v = nums[:2]
    if isinstance(v, (int, float)):
        return float(v), float(v)
    if not isinstance(v, (list, tuple)):
        return None
    vals = []
    for x in list(v)[:2]:
        if isinstance(x, str):
            r = _range(x)
            x = None if r is None else (r[0] if r[0] is not None else r[1])
        vals.append(float(x) if isinstance(x, (int, float)) else None)
    if len(vals) == 1:
        return (vals[0], vals[0]) if vals[0] is not None else None
    lo, hi = vals
    if lo is not None and lo <= OPEN_LOW:
        lo = None
    if hi is not None and hi >= OPEN_HIGH:
        hi = None
    if lo is None and hi is None:
        return None
    if lo is not None and hi is not None and lo > hi:
        lo, hi = hi, lo
    return lo, hi


def _fix_height(r: Range | None) -> Range | None:
    """Bảng ghi "1m55" / 1.55 -> cm."""
    if r and max(x for x in r if x is not None) < 3:
        return tuple(None if x is None else x * 100 for x in r)
    return r


def _ok(r: Range | None, lo: float, hi: float) -> bool:
    return bool(r) and all(x is None or lo <= x <= hi for x in r)


def _close_open(rows: list[dict]) -> None:
    """Khép các khoảng mở theo size liền kề (bảng xếp nhỏ -> lớn):
    "dưới 72" của M sau "dưới 66" của S -> 66–72; size đầu tiên lấy bước nhảy với size kế tiếp."""
    keys = {k for r in rows for k in r if k != "size"}
    for k in keys:
        idx = [i for i, r in enumerate(rows) if k in r]
        for j, i in enumerate(idx):
            lo, hi = rows[i][k]
            prev = rows[idx[j - 1]][k] if j > 0 else None
            nxt = rows[idx[j + 1]][k] if j + 1 < len(idx) else None
            if lo is None:
                if prev and prev[1] is not None:
                    lo = prev[1]
                elif nxt and nxt[1] is not None and nxt[1] > hi:
                    lo = hi - (nxt[1] - hi)
                else:
                    lo = hi * 0.9
            if hi is None:
                if nxt and nxt[0] is not None and nxt[0] > lo:
                    hi = nxt[0]
                elif prev and prev[0] is not None and lo > prev[0]:
                    hi = lo + (lo - prev[0])
                else:
                    hi = lo * 1.1
            if lo > hi:                       # bảng xếp lộn thứ tự -> khoảng hẹp quanh số đã biết
                lo, hi = (hi * 0.9, hi) if rows[i][k][0] is None else (lo, lo * 1.1)
            rows[i][k] = (round(lo, 1), round(hi, 1))


def clean_rows(rows: list[dict], chart_type: str) -> list[dict]:
    """Chuẩn hoá các dòng model đọc từ ảnh; bỏ dòng không có tên size hoặc không có số đo nào hợp lệ."""
    out = []
    for row in (rows or [])[:MAX_ROWS]:
        if not isinstance(row, dict):
            continue
        size = str(row.get("size") or "").strip()[:12]
        if not size:
            continue
        clean = {"size": size}
        # ảnh thường có thêm bảng cân nặng / chiều cao bên cạnh bảng số đo sản phẩm -> đọc cả 2 phần này
        body_keys = BODY_DIMS if chart_type != "garment" else {k: BODY_DIMS[k] for k in GARMENT_BODY_KEYS}
        for k, (_, (lo, hi), _) in body_keys.items():
            r = _range(row.get(k))
            if k == "height_cm":
                r = _fix_height(r)
            if _ok(r, lo, hi):
                clean[k] = r
        if chart_type == "garment":
            for k in (*GARMENT_DIMS, "length_cm"):
                r = _range(row.get(k))
                if _ok(r, 10, 200):
                    clean[k] = r
            # bảng ghi vòng sản phẩm (không phải ngang) -> chia 2 cho thống nhất
            for k, circ in (("chest_width_cm", "chest_circ_cm"), ("waist_width_cm", "waist_circ_cm"),
                            ("hip_width_cm", "hip_circ_cm")):
                r = _range(row.get(circ))
                if _ok(r, 40, 300) and k not in clean:
                    clean[k] = tuple(None if x is None else x / 2 for x in r)
        if len(clean) > 1:
            out.append(clean)
    _close_open(out)
    return out


def _fill_single_values(rows: list[dict], keys) -> None:
    """Bảng ghi 1 số cho mỗi size (vd eo 64 / 68 / 72) -> đổi thành khoảng, ranh giới là điểm giữa 2 size kề nhau."""
    for k in keys:
        idx = [i for i, r in enumerate(rows) if k in r]
        if len(idx) < 2 or any(rows[i][k][0] != rows[i][k][1] for i in idx):
            continue
        vals = [rows[i][k][0] for i in idx]
        for j, i in enumerate(idx):
            lo = (vals[j - 1] + vals[j]) / 2 if j > 0 else vals[j] - (vals[j + 1] - vals[j]) / 2
            hi = (vals[j] + vals[j + 1]) / 2 if j + 1 < len(vals) else vals[j] + (vals[j] - vals[j - 1]) / 2
            rows[i][k] = (lo, hi)


def _body_status(label: str, value: float, rng: tuple[float, float], tol: float) -> str:
    lo, hi = rng
    if lo <= value <= hi:
        return "vừa"
    if label == "Chiều cao":   # người cao hơn khoảng của size -> size đó ngắn
        if value > hi:
            return "hơi ngắn" if value - hi <= tol else "ngắn"
        return "hơi dài" if lo - value <= tol else "dài"
    if value > hi:
        return "hơi chật" if value - hi <= tol else "chật"
    return "hơi rộng" if lo - value <= tol else "rộng"


def _ease_status(ease: float) -> str:
    for limit, label in EASE_LEVELS:
        if ease < limit:
            return label
    return "rất rộng"


def _user_dims(user: dict) -> dict:
    return {k: user[k] for k in BODY_DIMS if user.get(k)}


def evaluate(rows: list[dict], chart_type: str, user: dict, fit_pref: str | None = None) -> dict:
    """So số đo người dùng với từng size của bảng. `rows` đã qua clean_rows, theo thứ tự nhỏ -> lớn như trong bảng."""
    rows = [dict(r) for r in rows]
    have = _user_dims(user)
    gdims = [k for k in GARMENT_DIMS if any(k in r for r in rows)] if chart_type == "garment" else []
    bdims = [k for k in BODY_DIMS if any(k in r for r in rows)]
    _fill_single_values(rows, bdims)
    needed = {GARMENT_DIMS[k][1] for k in gdims} | set(bdims)
    if not needed:
        return {"error": "Bảng không có số đo nào để so", "recommended_size": None}
    usable = needed & set(have)
    if not usable:
        names = {"height_cm": "chiều cao", "weight_kg": "cân nặng", "chest_cm": "vòng ngực", "waist_cm": "vòng eo",
                 "hip_cm": "vòng mông"}
        missing = [names[k] for k in BODY_DIMS if k in needed]
        return {"recommended_size": None, "need_measurements": True, "missing": missing,
                "answer_rule": f"Bảng size này tính theo {', '.join(missing)}. Hỏi người dùng 1 câu ngắn số đo đó "
                               "(có thể lưu ở mục Số đo của bạn), chưa nêu size."}

    # người thích mặc rộng/ôm: chỉ áp cho độ cử động của số đo sản phẩm, không áp cho khoảng cân nặng/chiều cao
    pref = {**PENALTY, **PREF_PENALTY.get(fit_pref, {})}
    table = []
    for r in rows:
        parts, garment_parts = {}, set()
        for k in gdims:
            body_key = GARMENT_DIMS[k][1]
            if k in r and body_key in have:
                width = sum(r[k]) / 2
                parts[GARMENT_DIMS[k][0]] = _ease_status(width * 2 - have[body_key])
                garment_parts.add(GARMENT_DIMS[k][0])
        for k in bdims:
            if k in r and k in have:
                label, _, tol = BODY_DIMS[k]
                parts[label] = _body_status(label, have[k], r[k], tol)
        if parts:
            score = sum((pref if p in garment_parts else PENALTY)[s] * WEIGHT[p] for p, s in parts.items()) \
                / sum(WEIGHT[p] for p in parts)
            table.append({"size": r["size"], "parts": parts, "score": round(score, 2), "garment": garment_parts})
    if not table:
        return {"recommended_size": None, "error": "Không so được số đo nào với bảng"}

    best = min(t["score"] for t in table)
    tied = [i for i, t in enumerate(table) if t["score"] - best <= 0.25]
    reasons = []
    pick = tied[0]
    loose = {"hơi rộng", "rộng", "rất rộng", "hơi dài", "dài"}
    tight = {"hơi chật", "chật", "hơi ngắn", "ngắn"}
    if len(tied) > 1 and set(table[tied[0]]["parts"].values()) <= loose | {"vừa"} \
            and set(table[tied[0]]["parts"].values()) & loose:
        # cả size nhỏ nhất trong nhóm hoà đã rộng/dài -> size lớn hơn chỉ rộng thêm
        pick = tied[0]
        reasons.append(f"Các size {', '.join(table[i]['size'] for i in tied)} đều rộng so với bạn; chọn size nhỏ nhất "
                       f"{table[pick]['size']}.")
    elif len(tied) > 1 and set(table[tied[-1]]["parts"].values()) <= tight | {"vừa"} \
            and set(table[tied[-1]]["parts"].values()) & tight:
        pick = tied[-1]
        reasons.append(f"Các size {', '.join(table[i]['size'] for i in tied)} đều chật so với bạn; chọn size lớn nhất "
                       f"{table[pick]['size']}.")
    elif len(tied) > 1:
        lean = None
        if fit_pref == "rộng":
            lean, why = "up", "bạn thích mặc rộng"
        elif fit_pref == "ôm":
            lean, why = "down", "bạn thích mặc ôm"
        else:
            lean, why = "up", "nằm giữa 2 size thì size lớn hơn dễ mặc hơn"
        pick = tied[-1] if lean == "up" else tied[0]
        reasons.append(f"Bạn nằm giữa {table[tied[0]]['size']} và {table[tied[-1]]['size']}; chọn "
                       f"{table[pick]['size']} vì {why}.")

    rec = table[pick]["size"]
    # bảng số đo sản phẩm: "rộng" (dư 14–22cm) vẫn là một kiểu mặc, không phải quá cỡ như ở bảng số đo người

    def slightly_off(t: dict, bigger: bool) -> bool:
        return all(st in (LOOSE_OK | ({"rộng"} if p in t["garment"] else set()) if bigger else TIGHT_OK)
                   for p, st in t["parts"].items())
    near = []
    for t_i, t in enumerate(table):
        if t_i == pick:
            t["verdict"] = "Đề xuất"
        elif t["score"] - table[pick]["score"] <= 1.0 or (
                abs(t_i - pick) == 1 and slightly_off(t, t_i > pick)):
            t["verdict"] = "Hợp nếu thích mặc rộng" if t_i > pick else "Hợp nếu thích mặc ôm"
            near.append((abs(t_i - pick), -t_i, t["size"]))   # gần nhất; bằng nhau thì size lớn hơn
        else:
            t["verdict"] = "Không nên"
    alt = min(near)[2] if near else None
    names = {"chest_cm": "vòng ngực", "waist_cm": "vòng eo", "hip_cm": "vòng mông", "height_cm": "chiều cao",
             "weight_kg": "cân nặng"}
    unused = [names[k] for k in BODY_DIMS if k in needed - usable]
    if unused:
        reasons.append(f"Chưa có {', '.join(unused)} của bạn nên chỉ so theo "
                       f"{', '.join(names[k] for k in BODY_DIMS if k in usable)}; có thêm số đo này sẽ chính xác hơn.")
    if gdims and usable & {GARMENT_DIMS[k][1] for k in gdims}:
        reasons.append("Bảng ghi số đo sản phẩm: so vòng sản phẩm với vòng của bạn, dư 4–14cm là vừa "
                       "(quy ước chung của ngành may, chỉ gần đúng).")
    used = {k: have[k] for k in usable}
    return {
        "recommended_size": rec,
        "alternative_size": alt,
        "size_table": [{k: v for k, v in t.items() if k not in ("score", "garment")} for t in table],
        "chart_type": chart_type,
        "used_measurements": used,
        "fit_pref": fit_pref,
        "reasons": reasons,
        "source": SOURCE,
    }
