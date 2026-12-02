"""Test chạy trên database RIÊNG (<tên DB dev>_test), không đụng dữ liệu dev.

File này được pytest nạp trước mọi test, nên đổi DATABASE_URL ở đây trước khi app.config/app.db
được import. Database test được tạo tự động nếu chưa có.
"""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from dotenv import dotenv_values

_ROOT_ENV = os.path.join(os.path.dirname(__file__), "..", "..", ".env")
_dev_url = os.environ.get("DATABASE_URL") or dotenv_values(_ROOT_ENV).get(
    "DATABASE_URL", "postgresql+psycopg://agent:agent_dev_pw@localhost:5433/shopping_agent")
_url = make_url(_dev_url)
if not _url.database.endswith("_test"):
    _url = _url.set(database=f"{_url.database}_test")
os.environ["DATABASE_URL"] = _url.render_as_string(hide_password=False)


def _ensure_test_database() -> None:
    admin = create_engine(_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as c:
            if not c.execute(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": _url.database}).first():
                c.execute(text(f'CREATE DATABASE "{_url.database}"'))
    except Exception:
        pass  # Postgres chưa chạy -> các test cần DB sẽ tự skip
    finally:
        admin.dispose()


_ensure_test_database()


def pytest_sessionstart(session):
    try:
        from app.db import engine, init_db
        engine.connect().close()
        init_db()
    except Exception:
        pass
