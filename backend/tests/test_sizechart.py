"""Tư vấn size theo bảng size của shop (ảnh chụp)."""
from agent.sizechart import clean_rows, evaluate
from agent.tools import ToolBox
from tests.test_agent import FakeProvider, prod

BODY = [{"size": "S", "height_cm": "1m50-1m58", "weight_kg": [40, 47]},
        {"size": "M", "height_cm": [1.58, 1.65], "weight_kg": [47, 54]},
        {"size": "L", "height_cm": [165, 172], "weight_kg": [54, 62]},
        {"size": "XL", "height_cm": [170, 178], "weight_kg": [62, 70]}]
GARMENT = [{"size": "M", "chest_width_cm": 50, "length_cm": 68}, {"size": "L", "chest_width_cm": 53},
           {"size": "XL", "chest_circ_cm": 112}]


def verdicts(r):
    return {t["size"]: t["verdict"] for t in r["size_table"]}


def test_clean_rows_parses_formats_and_drops_junk():
    rows = clean_rows([*BODY, {"size": ""}, {"size": "XXL"}, "rác", {"size": "3XL", "weight_kg": [999]}], "body")
    assert [r["size"] for r in rows] == ["S", "M", "L", "XL"]
    assert rows[0]["height_cm"] == (150, 158) and rows[1]["height_cm"] == (158, 165)
    g = clean_rows(GARMENT, "garment")
    assert g[2]["chest_width_cm"] == (56, 56)            # vòng 112 -> ngang 56


def test_body_chart_in_range():
    r = evaluate(clean_rows(BODY, "body"), "body", {"height_cm": 160, "weight_kg": 53})
    assert r["recommended_size"] == "M"
    m = next(t for t in r["size_table"] if t["size"] == "M")
    assert m["parts"] == {"Chiều cao": "vừa", "Cân nặng": "vừa"}
    assert verdicts(r)["XL"] == "Không nên"


def test_between_sizes_follows_fit_pref():
    rows = clean_rows(BODY, "body")
    user = {"height_cm": 166, "weight_kg": 54}            # ranh giới M / L
    assert evaluate(rows, "body", user)["recommended_size"] == "L"
    assert evaluate(rows, "body", user, fit_pref="ôm")["recommended_size"] == "M"
    r = evaluate(rows, "body", user, fit_pref="rộng")
    assert r["recommended_size"] == "L" and "thích mặc rộng" in r["reasons"][0]


def test_single_value_columns_become_ranges():
    rows = clean_rows([{"size": "26", "waist_cm": 64}, {"size": "27", "waist_cm": 67}, {"size": "28", "waist_cm": 70}], "body")
    r = evaluate(rows, "body", {"waist_cm": 68})
    assert r["recommended_size"] == "27" and verdicts(r)["28"] == "Hợp nếu thích mặc rộng"
    assert verdicts(r)["26"] == "Không nên"


def test_garment_chart_uses_ease_and_fit_pref():
    rows = clean_rows(GARMENT, "garment")
    r = evaluate(rows, "garment", {"chest_cm": 88})       # M: vòng 100, dư 12cm -> vừa
    assert r["recommended_size"] == "M" and verdicts(r)["L"] == "Hợp nếu thích mặc rộng"
    assert evaluate(rows, "garment", {"chest_cm": 88}, fit_pref="rộng")["recommended_size"] == "L"


def test_missing_measurement_asks_for_it():
    r = evaluate(clean_rows(GARMENT, "garment"), "garment", {"height_cm": 170, "weight_kg": 60})
    assert r["recommended_size"] is None and r["need_measurements"] and r["missing"] == ["vòng ngực"]


def toolbox(profile=None):
    tb = ToolBox([FakeProvider([prod("1", "Áo thun nữ", 150_000), prod("2", "Áo thun nữ basic", 180_000)])])
    tb.search_products("áo thun")
    tb.profile = profile or {}
    return tb


def test_tool_remembers_chart_and_size_advice_uses_it():
    tb = toolbox({"height_cm": 160, "weight_kg": 53, "fit_pref": "vừa"})
    r = tb.call("size_from_chart", {"ref": "P1", "chart_type": "body", "rows": BODY})
    assert r["recommended_size"] == "M" and r["measurements_source"] == "saved" and r["ref"] == "P1"
    again = tb.call("size_from_chart", {"ref": "p1"})                       # không gửi lại ảnh
    assert again["recommended_size"] == "M"
    via_advice = tb.call("size_advice", {"ref": "P1", "height_cm": 170, "weight_kg": 60})
    assert via_advice["recommended_size"] == "L" and via_advice["measurements_source"] == "chat"
    assert tb.call("size_from_chart", {"ref": "P9"})["error"]
    unknown = tb.call("size_from_chart", {"ref": "P9", "rows": BODY})       # mã sai nhưng có bảng -> vẫn tính
    assert unknown["recommended_size"] and unknown["ref"] is None and "P9" in unknown["note"]
    assert "answer_rule" in tb.call("size_from_chart", {"ref": "P2"})        # chưa có bảng


def test_all_loose_picks_smallest_and_all_tight_picks_largest():
    rows = clean_rows([{"size": "M", "chest_cm": [84, 88], "waist_cm": [66, 70], "hip_cm": [90, 94]},
                       {"size": "L", "chest_cm": [88, 92], "waist_cm": [70, 74], "hip_cm": [94, 98]}], "body")
    small = {"chest_cm": 70, "waist_cm": 55, "hip_cm": 76}       # nhỏ hơn mọi size
    assert evaluate(rows, "body", small, fit_pref="vừa")["recommended_size"] == "M"
    big = {"chest_cm": 110, "waist_cm": 95, "hip_cm": 115}       # lớn hơn mọi size
    assert evaluate(rows, "body", big, fit_pref="ôm")["recommended_size"] == "L"


def test_upper_bound_only_chart():
    """Bảng ghi "dưới 66" / "dưới 48kg": khoảng mở được khép theo size liền kề (model có thể gửi chữ, [0, x] hoặc [null, x])."""
    img = [("S", "dưới 66", "dưới 48kg"), ("M", "dưới 72", "dưới 52kg"), ("L", "eo dưới 80", "dưới 58kg"),
           ("XL", "dưới 86", "dưới 65kg")]
    as_text = [{"size": s, "waist_cm": w, "weight_kg": k} for s, w, k in img]
    as_zero = [{"size": s, "waist_cm": [0, float(w.split()[-1])], "weight_kg": [0, float(k.split()[-1][:-2])]}
               for s, w, k in img]
    as_null = [{"size": s, "waist_cm": [None, float(w.split()[-1])], "weight_kg": [None, float(k.split()[-1][:-2])]}
               for s, w, k in img]
    for rows in (as_text, as_zero, as_null):
        c = clean_rows(rows, "body")
        assert [r["waist_cm"] for r in c] == [(60, 66), (66, 72), (72, 80), (80, 86)]
        assert c[1]["weight_kg"] == (48, 52)
    r = evaluate(clean_rows(as_text, "body"), "body", {"weight_kg": 47, "waist_cm": 64})
    assert r["recommended_size"] == "S" and verdicts(r)["XL"] == "Không nên"
    assert clean_rows([{"size": "XL", "weight_kg": "trên 65kg"}], "body")[0]["weight_kg"] == (65, 71.5)


def test_garment_chart_with_weight_table_works_without_chest():
    """Ảnh có bảng số đo sản phẩm + bảng cân nặng "<55kg": thiếu vòng ngực vẫn tư vấn theo cân nặng."""
    rows = clean_rows([{"size": "M", "length_cm": 66, "chest_width_cm": 58, "weight_kg": [0, 55]},
                       {"size": "L", "length_cm": 67, "chest_width_cm": 59, "weight_kg": [0, 68]},
                       {"size": "XL", "length_cm": 69, "chest_width_cm": 60, "weight_kg": [0, 78]},
                       {"size": "2XL", "length_cm": 70, "chest_width_cm": 62, "weight_kg": [0, 90]}], "garment")
    assert [r["weight_kg"] for r in rows][:2] == [(42, 55), (55, 68)]
    r = evaluate(rows, "garment", {"height_cm": 160, "weight_kg": 48}, "vừa")
    assert r["recommended_size"] == "M" and verdicts(r)["L"] == "Không nên"
    assert "Chưa có vòng ngực" in r["reasons"][0]
    assert evaluate(rows, "garment", {"weight_kg": 62})["recommended_size"] == "L"
    assert "Ngực" in evaluate(rows, "garment", {"weight_kg": 62, "chest_cm": 96})["size_table"][0]["parts"]
