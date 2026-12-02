"""Gợi ý size từ tên sản phẩm. Các tên dưới đây lấy từ SP TikTok thật trong DB (01/12/2026)."""
from agent.sizing import SRC_SHOP, advise, parse_fit, parse_sizes, parse_weight_range
from agent.tools import ToolBox
from tests.test_agent import FakeProvider, prod

FREESIZE_KG = "ÁO KHOÁC CHỐNG NẮNG PC COTTON FORM BOXY LOGO NÓN 4 TÚI MÃ (BKC)  FREESIZE (40-65)KG"
NU_45_65 = "Áo Gió Trơn Nhăn 2 Lớp (Có Mũ), Form rộng Cho Nữ Từ 45-65kg"
WIDE_RANGE = "(Size từ 9 - 90kg) Áo Thun Trơn Basic Nhiều Màu Sắc Vải Poly Thái Thoáng Mát Dầy Dặn Co Dãn 4 Chiều"
BIGSIZE = "【Mạng đỏ.】 N ÁO HOODIE UNISEX FORM RỘNG NAM NỮ GẤU NGƯỢC CÓ BIGSIZE 35kg đến hơn 100kg chất nỉ dày đẹp"
UNDER_60 = "Áo Khoác Nỉ Nữ Dáng Croptop Forgirl Hoodie Zip Trơn Chất Liệu Dày Dặn Thu Đông Siêu Xinh Freesize Dưới 60kg"
ZAAGAT = "ZAAGAT Áo Phao Lót Lông Cừu Form Boxy Chống Rét Đại Hàn Khoác Nam Nữ Chất Liệu Bông Màu Trắng Đen Nâu Size M L XL"
P7 = "【Mạng đỏ.】 Áo Phao Lót Lông Cừu Cổ vải Cao Cấp, Áo Khoác Unisex Nam Nữ Đại Hàn Dày Dặn Chống Rét Giữ Ấm"


def test_parse_weight_range():
    assert parse_weight_range(FREESIZE_KG) == (40, 65)
    assert parse_weight_range(NU_45_65) == (45, 65)
    assert parse_weight_range(WIDE_RANGE) == (9, 90)
    assert parse_weight_range(BIGSIZE) == (35, None)       # "đến HƠN 100kg" -> không giới hạn trên
    assert parse_weight_range(UNDER_60) == (None, 60)
    assert parse_weight_range(P7) is None
    assert parse_weight_range("Quần Jean Suông Nữ 93/98/102/105cm") is None


def test_parse_sizes_needs_a_run_or_size_word():
    assert parse_sizes(ZAAGAT) == ["M", "L", "XL"]
    assert parse_sizes("Áo thun S/M/L/2XL") == ["S", "M", "L", "XXL"]
    assert parse_sizes("Áo sơ mi size L") == ["L"]
    assert parse_sizes("Đủ Size Từ S-2XL (40-65kg)") == ["S", "M", "L", "XL", "XXL"]   # khoảng size
    assert parse_sizes("size từ M - 2XL") == ["M", "L", "XL", "XXL"]
    assert parse_sizes("cho nữ size S đến XL") == ["S", "M", "L", "XL"]
    assert parse_sizes("Áo M Shop L") == []              # chữ M, L lẻ không phải size
    assert parse_sizes(P7) == []
    assert parse_sizes("Chân Váy Dài Cho Nữ, Size Lớn") == []    # "L" của "Lớn"
    assert parse_sizes("ĐEN TRẮNG XÁM. Size từ 40kg đến 100kg") == []


def test_parse_fit():
    assert parse_fit(ZAAGAT) == "rộng"
    assert parse_fit("Áo thun nữ ôm body cổ vuông") == "ôm"
    assert parse_fit(P7) is None


def test_inside_freesize_range_is_high_confidence():
    r = advise(FREESIZE_KG, 175, 64, "nam")
    assert r["recommended_size"] == "Freesize" and r["confidence"] == "cao"
    assert any("40–65kg" in x["text"] and x["source"] == SRC_SHOP for x in r["reasons"])
    assert any("sát giới hạn trên" in x["text"] for x in r["reasons"])   # 64kg sát 65kg


def test_outside_range_warns():
    r = advise(NU_45_65, 175, 70, "nữ")
    assert r["recommended_size"] is None and r["confidence"] == "cao"
    assert any("NGOÀI" in x["text"] for x in r["reasons"])


def test_gender_mismatch_is_mentioned():
    r = advise(NU_45_65, 175, 64, "nam")
    assert any("dành cho nữ" in x["text"] for x in r["reasons"])


def test_wide_range_falls_back_to_general_chart():
    # "9–90kg" là cả dải size của shop -> không chốt được từ shop, dùng bảng chung
    r = advise(WIDE_RANGE, 175, 64, "nam")
    assert r["recommended_size"] == "M" and r["confidence"] == "trung bình"
    assert any("9–90kg" in x["text"] for x in r["reasons"])


def test_general_chart_lookup():
    from agent.sizing import reference_size
    assert reference_size("nam", 175, 64) == ("L", "M")        # cao hợp L, nặng hợp M
    assert reference_size("nữ", 158, 48) == ("S", "S")
    assert reference_size("nam", 150, 45) == ("S", "S")         # thấp hơn bảng -> size nhỏ nhất
    assert reference_size("nam", 190, 95) == ("XXL", "XXL")     # cao hơn bảng -> size lớn nhất
    assert reference_size(None, 175, 64) is None


def test_fit_picks_between_height_and_weight_size():
    boxy = advise(ZAAGAT, 175, 64, "nam")                       # form boxy rộng sẵn -> size nhỏ hơn
    assert (boxy["recommended_size"], boxy["alternative_size"]) == ("M", "L")
    slim = advise("Áo thun nam ôm body cổ tròn", 175, 64, "nam")  # form ôm -> size lớn hơn
    assert (slim["recommended_size"], slim["alternative_size"]) == ("L", "M")
    plain = advise("Áo khoác nam", 175, 64)                     # SP ghi "nam" -> dùng bảng nam
    assert (plain["recommended_size"], plain["alternative_size"]) == ("M", "L")
    assert any("shopee.vn" in x["source"] for x in boxy["reasons"])   # có ghi nguồn bảng size


def test_unisex_without_gender_asks_when_charts_disagree():
    r = advise(P7, 175, 64)                                     # unisex, nam -> M/L, nữ -> XL
    assert r["needs_gender"] and r["recommended_size"] is None and "answer_rule" in r
    assert advise(P7, 175, 64, "nam")["recommended_size"] == "M"


def test_size_advice_tool():
    tb = ToolBox([FakeProvider([prod("1", FREESIZE_KG, 200_000)])])
    tb.search_products("áo khoác")
    r = tb.size_advice("p1", 175, 64)
    assert r["ref"] == "P1" and r["recommended_size"] == "Freesize"
    assert "error" in tb.size_advice("P9", 175, 64)
    assert "error" in tb.size_advice("P1", 75, 64)                 # nhập nhầm 1m75 = 75cm


def test_size_summary_in_brief():
    from agent.sizing import size_summary
    assert size_summary(NU_45_65) == "45–65kg"
    assert size_summary(ZAAGAT) == "size M, L, XL"
    assert size_summary(P7) is None


def test_size_advice_ignores_gender_user_never_said():
    from agent.sizing import user_genders
    assert user_genders(["áo phao 500k", "175cm 64kg mặc size gì"]) == set()
    assert user_genders(["áo khoác nữ trắng"]) == {"nữ"}
    assert user_genders(["mua cho bạn trai"]) == {"nam"}
    assert user_genders(["đồ Việt Nam", "áo unisex nam nữ"]) == set()

    tb = ToolBox([FakeProvider([prod("1", P7, 400_000)])])
    tb.search_products("áo phao")
    tb.user_texts = ["áo phao 500k", "175cm 64kg mặc size gì"]
    r = tb.size_advice("P1", 175, 64, gender="nam")              # LLM tự đoán "nam" -> bỏ qua, phải hỏi
    assert r.get("needs_gender") and r["recommended_size"] is None
    tb.user_texts.append("mình là nam")
    r = tb.size_advice("P1", 175, 64, gender="nam")
    assert r["recommended_size"] == "M"
    # UI hiện cả size theo chiều cao/cân nặng và số đo người dùng nhập
    assert (r["chart_size_by_height"], r["chart_size_by_weight"]) == ("L", "M")
    assert (r["height_cm"], r["weight_kg"]) == (175, 64)


def test_size_advice_uses_saved_profile():
    tb = ToolBox([FakeProvider([prod("1", P7, 400_000)])])
    tb.search_products("áo phao")
    tb.user_texts = ["áo phao 500k", "mẫu này mặc size gì"]
    r = tb.size_advice("P1")                                       # chưa có số đo -> báo hỏi lại
    assert r.get("need_measurements") and "recommended_size" not in r
    tb.profile = {"height_cm": 175, "weight_kg": 64, "gender": "nam"}
    r = tb.size_advice("P1")                                       # dùng số đo + giới tính đã lưu
    assert r["recommended_size"] == "M" and r["measurements_source"] == "saved"
    assert (r["height_cm"], r["weight_kg"]) == (175, 64)
    r = tb.size_advice("P1", 160, 50)                              # số trong chat được ưu tiên
    assert r["measurements_source"] == "chat" and r["height_cm"] == 160
    tb.user_texts.append("mua cho bạn gái")                        # người dùng nói khác hồ sơ -> theo chat
    assert tb.size_advice("P1", 160, 50) == {**tb.size_advice("P1", 160, 50, gender="nữ")}
