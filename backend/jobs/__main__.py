"""Các job chạy định kỳ.

  python -m jobs daily          # toàn bộ: cập nhật giá TikTok đang theo dõi -> gửi email báo giá
  python -m jobs refresh        # chỉ cập nhật giá TikTok đang được theo dõi
  python -m jobs alerts         # chỉ kiểm tra điều kiện + gửi email
"""
import argparse
import logging

from app.db import SessionLocal, init_db
from jobs.prices import refresh_tiktok, send_alerts


def main() -> None:
    ap = argparse.ArgumentParser(prog="jobs")
    ap.add_argument("cmd", choices=["daily", "refresh", "alerts"])
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    init_db()
    with SessionLocal() as s:
        if args.cmd in ("daily", "refresh"):
            print("tiktok:", refresh_tiktok(s))
        if args.cmd in ("daily", "alerts"):
            print("alerts:", send_alerts(s))


if __name__ == "__main__":
    main()
