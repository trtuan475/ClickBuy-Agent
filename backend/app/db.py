from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Bật extension pgvector rồi tạo bảng. (Khi schema ổn định sẽ chuyển sang Alembic.)"""
    import app.models  # noqa: F401  -- đăng ký model vào Base.metadata

    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    # create_all không thêm cột cho bảng đã có -> thêm tay các cột mới
    with engine.begin() as conn:
        for col, typ in (("fit_pref", "VARCHAR(10)"), ("chest_cm", "INTEGER"), ("waist_cm", "INTEGER"),
                         ("hip_cm", "INTEGER")):
            conn.execute(text(f"ALTER TABLE user_profiles ADD COLUMN IF NOT EXISTS {col} {typ}"))
