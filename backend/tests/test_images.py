"""Test tìm bằng ảnh: xử lý ảnh, agent nhận ảnh, API nhận ảnh (LLM giả)."""
import base64
import io
import json

import pytest
from PIL import Image

from agent.agent import IMAGE_PLACEHOLDER, ShoppingAgent
from agent.images import MAX_SIDE, ImageError, decode_data_url, prepare_image
from agent.tools import ToolBox
from tests.test_agent import ITEMS, FakeLLM, FakeProvider


def make_image(fmt="JPEG", size=(2000, 1500), exif=False) -> bytes:
    img = Image.new("RGB", size, (200, 30, 30))
    buf = io.BytesIO()
    kwargs = {}
    if exif:
        e = Image.Exif()
        e[0x010F] = "MayAnhRiengTu"          # Make
        kwargs["exif"] = e.tobytes()
    img.save(buf, fmt, **kwargs)
    return buf.getvalue()


def to_data_url(b: bytes, mime="image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(b).decode()


def decode_result(data_url: str) -> Image.Image:
    return Image.open(io.BytesIO(decode_data_url(data_url)))


def test_prepare_resizes_and_strips_metadata():
    out = decode_result(prepare_image(make_image(exif=True)))
    assert out.format == "JPEG" and max(out.size) == MAX_SIDE and out.size == (1024, 768)
    assert not out.getexif()                          # metadata (EXIF) đã bị bỏ


@pytest.mark.parametrize("fmt", ["PNG", "WEBP"])
def test_accepts_png_webp(fmt):
    assert decode_result(prepare_image(make_image(fmt, (300, 300)))).format == "JPEG"


def test_rejects_bad_input():
    with pytest.raises(ImageError, match="JPG, PNG"):
        prepare_image(make_image("GIF", (10, 10)))
    with pytest.raises(ImageError, match="Không đọc được"):
        prepare_image(b"day khong phai anh")
    with pytest.raises(ImageError, match="Không đọc được"):
        prepare_image(make_image()[:500])            # file bị cắt
    with pytest.raises(ImageError, match="định dạng"):
        decode_data_url("http://example.com/a.jpg")
    with pytest.raises(ImageError, match="hỏng"):
        decode_data_url("data:image/jpeg;base64,@@@")


class VisionLLM(FakeLLM):
    """Ghi lại message gửi đi để kiểm tra ảnh có được gửi kèm hay không."""

    def create(self, **kw):
        snapshot = json.loads(json.dumps(kw["messages"]))   # chụp lại đúng lúc gửi
        resp = super().create(**kw)
        self.requests[-1] = {**kw, "messages": snapshot}
        return resp


def test_agent_sends_image_once_then_drops_it():
    llm = VisionLLM()
    agent = ShoppingAgent(llm, ToolBox([FakeProvider(ITEMS)]), model="fake")
    url = prepare_image(make_image(size=(400, 400)))
    reply = agent.ask("", image_url=url)
    assert reply.text.startswith("Có 2")
    first_user = llm.requests[0]["messages"][1]["content"]
    assert first_user[0] == {"type": "text", "text": "Tìm sản phẩm giống trong ảnh"}
    assert first_user[1]["image_url"]["url"] == url
    # sau lượt hỏi: lịch sử chỉ còn chú thích, không còn ảnh
    assert agent.messages[1]["content"] == f"Tìm sản phẩm giống trong ảnh\n{IMAGE_PLACEHOLDER}"
    assert "base64" not in json.dumps(agent.messages)


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    from app.sessions import SessionStore
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "make_providers", lambda db: [FakeProvider(ITEMS)])
    monkeypatch.setattr(main, "open_db", lambda: __import__("contextlib").nullcontext())
    store = SessionStore(lambda: ShoppingAgent(FakeLLM(), main.ToolBox([]), model="fake"))
    main.app.dependency_overrides[main.get_sessions] = lambda: store
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def test_api_accepts_image_only(client):
    r = client.post("/chat", json={"image": to_data_url(make_image(size=(300, 300)))})
    assert r.status_code == 200 and len(r.json()["products"]) == 2


def test_api_rejects_bad_image_and_empty_request(client):
    r = client.post("/chat/stream", json={"message": "tìm cái này", "image": to_data_url(b"abc", "image/png")})
    assert r.status_code == 422 and "Không đọc được ảnh" in r.json()["detail"]
    assert client.post("/chat", json={"message": "  "}).status_code == 422
