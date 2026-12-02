"""Tạo extension + bảng.  Chạy:  python -m scripts.init_db  (trong thư mục backend)"""
from app.db import init_db

if __name__ == "__main__":
    init_db()
    print("DB initialized")
