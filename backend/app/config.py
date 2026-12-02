"""Cấu hình đọc từ biến môi trường / file .env ở thư mục gốc dự án."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]  # .../Project 3


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://agent:agent_dev_pw@localhost:5433/shopping_agent"


    # TikTok Shop Partner (app_key/app_secret lấy ở trang chi tiết app trong Partner Center)
    tiktok_app_key: str = ""
    tiktok_app_secret: str = ""
    tiktok_api_base: str = "https://open-api.tiktokglobalshop.com"
    tiktok_auth_base: str = "https://auth.tiktok-shops.com"
    tiktok_creator_auth_url: str = "https://shop.tiktok.com/alliance/creator/auth"

    # AccessTrade (mạng affiliate VN) — API key ở pub2.accesstrade.vn/profile/api_key
    accesstrade_token: str = ""
    accesstrade_api_base: str = "https://api.accesstrade.vn"

    # LLM (endpoint tương thích OpenAI). Mặc định Gemini; đổi model/nhà cung cấp chỉ cần sửa .env
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_model: str = "gemini-3.8-flash"
    llm_api_key: str = ""
    # model dự phòng khi model chính quá tải (503) / quá thời gian chờ; phân tách bằng dấu phẩy
    llm_fallback_models: str = "gemini-3-flash-preview"
    llm_timeout: float = 30

    # API: origin được phép gọi (frontend Next.js), phân tách bằng dấu phẩy
    cors_origins: str = "http://localhost:3000"

    # Đăng nhập: JWT ký bằng HS256
    jwt_secret: str = ""
    jwt_expire_days: int = 7

    # Email báo giá. smtp_host rỗng -> chế độ thử (ghi email ra data/outbox, không gửi)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_outbox_dir: str = "data/outbox"
    app_base_url: str = "http://localhost:3000"

    text_embed_dim: int = 1024
    image_embed_dim: int = 512

    def path(self, rel: str) -> Path:
        """Đường dẫn tương đối được tính từ gốc dự án."""
        p = Path(rel)
        return p if p.is_absolute() else ROOT_DIR / p


settings = Settings()
