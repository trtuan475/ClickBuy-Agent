"""Test xếp hạng + vòng tool calling của Agent với LLM giả (không cần mạng, không cần key)."""
import json
from types import SimpleNamespace as NS

from agent.agent import ShoppingAgent
from agent.ranking import score_products, term_in
from agent.tools import ToolBox


def prod(pid, name, price, sold=0, price_max=None, discount=None):
    return {"platform": "tiktok", "item_id": pid, "name": name, "price": price, "price_max": price_max,
            "sold": sold, "discount_pct": discount, "shop_name": "Shop", "url": f"https://shop.tiktok.com/view/product/{pid}",
            "raw": {"big": "x"}}


# --- ranking ---------------------------------------------------------------

def test_term_matching_accents_and_synonyms():
    assert term_in("trắng", "Áo khoác TRẮNG nữ")
    assert term_in("trắng", "Jacket White Unisex")              # đồng nghĩa tiếng Anh
    assert not term_in("trắng", "Áo khoác thời trang Hàn Quốc")  # không nhầm "trang"
    assert term_in("ao khoac", "Áo khoác gió")                   # người dùng gõ không dấu
    assert term_in("áo khoác", "Bomber jacket nam")
    assert not term_in("len", "Áo khoác lên đồ")                 # "lên" khác "len"


def test_ranking_prefers_type_then_attributes():
    ps = [
        prod("1", "Áo len nam cao cấp", 300_000, sold=90_000),        # sai loại dù bán rất chạy
        prod("2", "Áo khoác gió nam", 400_000, sold=5_000),
        prod("3", "Áo khoác trắng nữ form rộng", 450_000, sold=800),
    ]
    ranked = score_products(ps, "áo khoác", ["trắng"], price_max=700_000)
    assert [p["item_id"] for p in ranked] == ["3", "2", "1"]
    assert ranked[0]["_matched"] == ["trắng"] and ranked[1]["_unmatched"] == ["trắng"]
    assert not ranked[2]["_type_ok"]


def test_budget_prefers_all_variants_within_budget():
    a = prod("a", "Áo khoác", 10_000, price_max=900_000)   # chỉ phân loại rẻ nhất vừa ngân sách
    b = prod("b", "Áo khoác", 500_000, price_max=650_000)
    assert [p["item_id"] for p in score_products([a, b], "áo khoác", [], price_max=700_000)] == ["b", "a"]


# --- toolbox ----------------------------------------------------------------

class FakeProvider:
    platform = "tiktok"

    def __init__(self, items):
        self.items, self.queries = items, []

    def search(self, q):
        self.queries.append(q)
        return [p for p in self.items if not q.price_max or p["price"] <= q.price_max]


ITEMS = [prod("1", "Áo len nam", 300_000, 90_000), prod("2", "Áo khoác gió nam", 400_000, 5_000),
         prod("3", "Áo khoác trắng nữ", 450_000, 800), prod("4", "Áo khoác da", 900_000, 100)]


def test_search_tool_filters_wrong_type_and_assigns_refs():
    provider = FakeProvider(ITEMS)
    tb = ToolBox([provider])
    r = tb.search_products("áo khoác", ["trắng"], price_max=700_000)
    assert provider.queries[0].keywords == ["áo khoác trắng"]
    # mã P1, P2... theo giá tăng dần (thứ tự hiển thị trên UI)
    assert [p["name"] for p in r["products"]] == ["Áo khoác gió nam", "Áo khoác trắng nữ"]
    assert [p["ref"] for p in r["products"]] == ["P1", "P2"]
    assert r["products"][0]["attributes_not_in_title"] == ["trắng"]
    # tìm lại cùng sản phẩm -> giữ nguyên mã
    again = {p["name"]: p["ref"] for p in tb.search_products("áo khoác", sort="price")["products"]}
    assert again["Áo khoác gió nam"] == "P1" and again["Áo khoác trắng nữ"] == "P2"


def test_tool_errors_are_returned_not_raised():
    class Broken:
        platform = "tiktok"
        def search(self, q):
            raise RuntimeError("429")
    tb = ToolBox([Broken()])
    assert tb.search_products("áo")["errors"] == ["tiktok: 429"]
    assert "error" in tb.call("search_products", '{"wrong_arg": 1}')
    assert "error" in tb.call("not_a_tool", "{}")


# --- agent loop -------------------------------------------------------------

class FakeLLM:
    """Giả lập API chat.completions: lượt 1 gọi tool, lượt 2 trả lời dựa trên kết quả tool."""

    def __init__(self):
        self.requests = []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **kw):
        """Trả stream như API thật: tool call bị chia nhỏ (arguments nối dần), chữ đến từng mảnh."""
        self.requests.append(kw)
        assert kw.get("stream") is True
        chunk = lambda **d: NS(choices=[NS(delta=NS(content=d.get("content"), tool_calls=d.get("tool_calls")))])
        if len(self.requests) == 1:
            args = json.dumps({"product_type": "áo khoác", "attributes": ["trắng"], "price_max": 700000})
            head = NS(index=0, id="c1", type="function", function=NS(name="search_products", arguments=""),
                      extra_content={"google": {"thought_signature": "sig"}})
            return iter([chunk(content="Để mình tìm"),          # chữ "mở đầu" trước khi gọi tool
                         chunk(tool_calls=[head]),
                         chunk(tool_calls=[NS(index=0, function=NS(arguments=args[:10]))]),
                         chunk(tool_calls=[NS(index=0, function=NS(arguments=args[10:]))])])
        data = json.loads(kw["messages"][-1]["content"])
        text = f"Có {data['found']} sản phẩm: [{data['products'][0]['ref']}]"
        return iter([chunk(content=text[:4]), chunk(content=text[4:]), NS(choices=[])])


def test_agent_runs_tool_loop():
    llm = FakeLLM()
    agent = ShoppingAgent(llm, ToolBox([FakeProvider(ITEMS)]), model="fake")
    reply = agent.ask("áo khoác trắng 700k")
    assert reply.text == "Có 2 sản phẩm: [P1]"
    assert [p["ref"] for p in reply.products] == ["P1", "P2"]
    assert "raw" not in reply.products[0]                       # không gửi dữ liệu thô ra UI
    assert reply.tool_calls[0]["name"] == "search_products"
    roles = [m["role"] for m in agent.messages]
    assert roles == ["system", "user", "assistant", "tool", "assistant"]
    assert llm.requests[0]["tools"][0]["function"]["name"] == "search_products"
    call = agent.messages[2]["tool_calls"][0]                    # tool call ghép lại đầy đủ từ các mảnh
    assert json.loads(call["function"]["arguments"])["price_max"] == 700000
    assert call["extra_content"]["google"]["thought_signature"] == "sig"   # Gemini bắt buộc gửi lại


def test_agent_streams_text_and_resets_preamble():
    agent = ShoppingAgent(FakeLLM(), ToolBox([FakeProvider(ITEMS)]), model="fake")
    events = list(agent.run("áo khoác trắng 700k"))
    kinds = [e["type"] for e in events]
    assert kinds[:2] == ["delta", "reset"]                       # "Để mình tìm" bị xoá khi model gọi tool
    assert kinds.index("products") < kinds.index("answer")
    streamed = "".join(e["text"] for e in events[kinds.index("products"):] if e["type"] == "delta")
    assert streamed == events[-1]["reply"].text == "Có 2 sản phẩm: [P1]"


def test_falls_back_when_primary_model_overloaded():
    import httpx
    import openai

    llm = FakeLLM()
    real_create = llm.create
    used = []

    def create(**kw):
        used.append(kw["model"])
        if kw["model"] == "busy-model":
            raise openai.APITimeoutError(request=httpx.Request("POST", "https://x"))
        return real_create(**kw)

    llm.chat.completions.create = create
    agent = ShoppingAgent(llm, ToolBox([FakeProvider(ITEMS)]), model="busy-model")
    agent.models = ["busy-model", "backup-model"]
    reply = agent.ask("áo khoác trắng 700k")
    assert reply.model == "backup-model" and reply.text.startswith("Có 2")
    assert used == ["busy-model", "backup-model", "backup-model"]  # bước 2 dùng luôn model đã chạy được


def test_clean_product_type_strips_attributes():
    from agent.tools import clean_product_type
    assert clean_product_type("váy đen đi tiệc", ["đen", "đi tiệc"]) == "váy"
    assert clean_product_type("áo khoác", ["trắng"]) == "áo khoác"
    assert clean_product_type("trắng", ["trắng"]) == "trắng"   # không để rỗng


def test_diversify_keeps_slots_for_each_platform():
    from agent.tools import diversify
    ranked = [{"platform": "tiktok", "n": i} for i in range(8)] + [{"platform": "other", "n": 100 + i} for i in range(3)]
    out = diversify(ranked, 6)
    assert [p["n"] for p in out] == [0, 1, 2, 3, 100, 101]        # 4 SP tốt nhất sàn A + 2 SP tốt nhất sàn B
    assert diversify(ranked[:8], 6) == ranked[:6]                  # chỉ 1 sàn -> như cũ
    assert len(diversify(ranked, 1)) == 1


def test_diversify_only_reserves_relevant_items():
    from agent.tools import diversify
    ranked = [{"platform": "tiktok", "n": i, "ok": True} for i in range(8)] + \
             [{"platform": "other", "n": 100, "ok": False}, {"platform": "other", "n": 101, "ok": True}]
    out = diversify(ranked, 6, eligible=lambda p: p["ok"])
    assert [p["n"] for p in out] == [0, 1, 2, 3, 4, 101]   # váy bầu (không khớp thuộc tính) không được giữ chỗ


def test_zero_budget_means_no_limit():
    provider = FakeProvider(ITEMS)
    r = ToolBox([provider]).search_products("áo khoác", price_min=0, price_max=0)
    assert provider.queries[0].price_max is None and provider.queries[0].price_min is None
    assert r["found"] == 3                       # cả áo khoác da 900k cũng được tính
    from providers.accesstrade import in_budget
    assert in_budget({"price": 500_000}, 0, 0)


def test_gender_conflict_rules():
    from agent.ranking import gender_conflict
    assert gender_conflict("Áo Thun Nữ Ôm Body Cổ Tròn", "nam")
    assert not gender_conflict("Áo thun nam LOCAL BRAND", "nam")
    assert not gender_conflict("Áo thun Unisex form rộng", "nam")            # unisex hợp cả 2
    assert not gender_conflict("Áo thun nam nữ cặp đôi", "nữ")
    assert not gender_conflict("Áo thun cotton trơn", "nam")                 # không ghi giới tính -> giữ
    assert not gender_conflict("Áo thun nữ Made in Việt Nam", "nữ")         # "Việt Nam" không phải đồ nam
    assert gender_conflict("Đầm nữ hàng Việt Nam", "nam")
    assert not gender_conflict("Áo Thun Nữ", None)


def test_search_uses_gender_and_skips_generic_attrs():
    items = [prod("m", "Áo thun nam phom rộng trắng", 150_000, 500),
             prod("f", "Áo Thun Nữ Ôm Body Cổ Tròn Tay Ngắn", 50_000, 90_000),
             prod("u", "Áo thun unisex cổ tròn", 120_000, 100)]
    provider = FakeProvider(items)
    r = ToolBox([provider]).search_products("áo thun", ["cổ tròn", "tay ngắn", "trắng", "nam"], price_max=200_000)
    # "nam" tách thành gender; thuộc tính chung chung không chiếm chỗ trong từ khoá
    assert provider.queries[0].keywords == ["áo thun nam trắng cổ tròn"]
    assert r["query"]["gender"] == "nam" and r["query"]["attributes"][0] == "trắng"
    assert [p["name"] for p in r["products"]] == ["Áo thun unisex cổ tròn", "Áo thun nam phom rộng trắng"]   # giá tăng dần


def test_fit_synonyms():
    assert term_in("phom rộng", "Áo thun nam Unisex from rộng ACT02")
    assert term_in("phom rộng", "Áo Thun Oversize Nam")
    assert not term_in("phom rộng", "Áo thun nam ôm body")


def test_brand_helpers():
    from agent.ranking import brand_match, clean_brand
    assert clean_brand(" Free shipping ") is None and clean_brand("GODMOTHER®") == "GODMOTHER"
    p = {"name": "Calem Club - Quần Jeans Ống Suông", "shop_name": "Calem.Club"}
    assert brand_match("CALEM CLUB", p) and brand_match("calemclub", p)
    assert brand_match("Davuba", {"name": "DAVUBA I Áo Phao Boxy", "shop_name": None})
    assert not brand_match("Zara", p) and not brand_match("ab", p)          # quá ngắn -> bỏ qua


def test_plain_and_type_rules():
    from agent.ranking import is_patterned, type_conflict
    assert is_patterned("Áo Thun Nam In Hình Vintage") and is_patterned("Áo thun kẻ sọc unisex")
    assert not is_patterned("Áo Thun Trơn Cotton, logo thêu nhỏ")             # ghi rõ "trơn"
    assert not is_patterned("Áo thun cotton cổ tròn")
    assert type_conflict("váy", "Chân Váy Dáng Dài Midi") and not type_conflict("váy", "Đầm Body Nữ")
    assert type_conflict("chân váy", "Đầm Body Nữ") and not type_conflict("chân váy", "Chân váy chữ A")


def test_search_with_brand_and_plain():
    items = [prod("a", "Áo Thun Nam In Hình Đường Phố", 150_000, 90_000),
             prod("b", "Áo thun nam cotton cổ tròn", 120_000, 5_000),
             prod("g", "Áo Thun Trơn Cotton GODMOTHER Premium", 199_000, 200)]
    provider = FakeProvider(items)
    r = ToolBox([provider]).search_products("áo thun", ["trơn"], gender="nam", brand_text="GODMOTHER")
    assert [q.keywords for q in provider.queries] == [["GODMOTHER áo thun"], ["áo thun nam trơn"]]
    names = [p["name"] for p in r["products"]]
    assert names[0] == "Áo Thun Trơn Cotton GODMOTHER Premium"               # trùng thương hiệu -> đầu
    assert "Áo Thun Nam In Hình Đường Phố" not in names                       # có hình in -> loại
    assert r["query"]["brand_text"] == "GODMOTHER"


class KeywordProvider:
    """Provider giả trả kết quả theo từ khoá (để kiểm tra chiến lược nhiều câu từ khoá)."""
    platform = "tiktok"

    def __init__(self, by_kw):
        self.by_kw, self.queries = by_kw, []

    def search(self, q):
        self.queries.append((q.keywords[0], q.extra.get("max_pages")))
        return list(self.by_kw.get(q.keywords[0], []))


def test_brand_fallback_and_anchor_keeps_wrong_type():
    target = prod("bj", "Áo Thắt Eo Ôm Body BYJANE 315", 150_000, 900)   # không có chữ "áo thun"
    provider = KeywordProvider({"BYJANE": [target], "áo thun nữ ôm body": [prod("x", "Áo thun nữ ôm body", 99_000)]})
    r = ToolBox([provider]).search_products("áo thun", ["ôm body"], gender="nữ", brand_text="BYJANE")
    # đợt 1 (song song): "thương hiệu + loại" + từ khoá chính; không ra SP trùng thương hiệu
    # -> đợt 2: thử riêng "BYJANE" (1 trang)
    assert set(provider.queries[:2]) == {("BYJANE áo thun", 1), ("áo thun nữ ôm body", None)}
    assert provider.queries[2] == ("BYJANE", 1)
    assert r["products"][0]["name"].startswith("Áo Thắt Eo")             # trùng thương hiệu: giữ dù sai loại


def test_alt_queries_only_for_image_or_few_results():
    many = [prod(str(i), f"Áo thun nam {i}", 100_000) for i in range(20)]
    provider = KeywordProvider({"áo thun nam": many})
    tb = ToolBox([provider])
    tb.search_products("áo thun", gender="nam", alt_queries=["áo phông basic"])
    assert [q for q, _ in provider.queries] == ["áo thun nam"]          # đủ kết quả, tìm bằng chữ -> không gọi thêm
    tb.query_image_hashes = [0]
    import agent.tools as tools_mod
    tools_mod.mark_same_image = lambda h, ps: 0
    tb.search_products("áo thun", gender="nam", alt_queries=["áo phông basic"])
    assert provider.queries[-1] == ("áo phông basic", 1)


def test_same_image_goes_first_even_if_unpopular(monkeypatch):
    import agent.visual as visual
    items = [prod("pop", "Áo thun nam bán chạy", 100_000, 90_000), prod("same", "Áo cotton basic", 120_000, 3)]
    items[0]["image_url"], items[1]["image_url"] = "https://img/pop.jpg", "https://img/same.jpg"
    fake = {"https://img/pop.jpg": [0xFFFFFFFF00000000], "https://img/same.jpg": [0x0000000000000001]}
    monkeypatch.setattr(visual, "_hashes_for", lambda url: fake[url])
    import agent.tools as tools_mod
    monkeypatch.setattr(tools_mod, "mark_same_image", visual.mark_same_image)
    tb = ToolBox([FakeProvider(items)])
    tb.query_image_hashes = [0x0000000000000000]
    r = tb.search_products("áo thun", gender="nam")
    assert r["same_image_found"] == 1
    assert r["products"][0]["name"] == "Áo cotton basic" and r["products"][0]["same_image"] is True
    assert "same_image" not in r["products"][1]


def test_phash_robust_to_resize_and_detects_different_images():
    import io
    from PIL import Image, ImageDraw
    from agent.imagehash import candidate_hashes, query_hashes, best_distance

    def draw(seed):
        img = Image.new("RGB", (400, 400), "white")
        d = ImageDraw.Draw(img)
        for i in range(6):
            x = (seed * 37 + i * 61) % 300
            d.rectangle([x, i * 60, x + 80, i * 60 + 50], fill=((seed * 50 + i * 40) % 255, 80, 160))
        return img

    def jpeg(img, size):
        b = io.BytesIO()
        img.resize(size).save(b, "JPEG", quality=60)
        return b.getvalue()

    a, b = draw(1), draw(7)
    assert best_distance(query_hashes(jpeg(a, (250, 250))), candidate_hashes(jpeg(a, (400, 400)))) <= 6
    assert best_distance(query_hashes(jpeg(b, (250, 250))), candidate_hashes(jpeg(a, (400, 400)))) >= 16


def test_exclude_shown_returns_only_new_products():
    # "tìm thêm": lần 2 không lặp lại SP đã đưa ra, SP mới nhận mã tiếp theo (P4...)
    items = [prod(str(i), f"Áo phao nam mẫu {i}", 400_000 + i * 1000, sold=1000 - i) for i in range(10)]
    provider = FakeProvider(items)
    tb = ToolBox([provider])
    first = tb.search_products("áo phao", price_max=600_000, limit=3)
    first_ids = {p["item_id"] for p in tb.registry.by_ref.values()}
    assert [p["ref"] for p in first["products"]] == ["P1", "P2", "P3"]

    again = tb.search_products("áo phao", price_max=600_000, limit=3)          # không bật -> trùng y như cũ
    assert [p["ref"] for p in again["products"]] == ["P1", "P2", "P3"]

    more = tb.search_products("áo phao", price_max=600_000, limit=3, exclude_shown=True)
    assert [p["ref"] for p in more["products"]] == ["P4", "P5", "P6"]
    assert more["excluded_already_shown"] == 3
    assert not first_ids & {tb.registry.by_ref[r]["item_id"] for r in tb.last_results}
    assert provider.queries[-1].limit > 20     # lấy thêm ứng viên để bù cho SP bị loại


def test_exclude_shown_when_nothing_new_left():
    tb = ToolBox([FakeProvider([prod("1", "Áo phao nam", 400_000)])])
    tb.search_products("áo phao")
    r = tb.search_products("áo phao", exclude_shown=True)
    assert r["found"] == 0 and r["products"] == []


def test_puffer_synonyms():
    assert term_in("áo phao", "Áo khoác phao nam chất liệu bông tấm")
    assert term_in("áo phao", "GODMOTHER Pufer Jacket Form Boxy")
    assert term_in("áo gió", "Áo khoác gió 2 lớp")
    assert not term_in("áo phao", "Áo khoác bomber nam")
