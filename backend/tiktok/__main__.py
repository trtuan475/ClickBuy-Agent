"""CLI TikTok.

  python -m tiktok auth-url                 # in link uỷ quyền cho tài khoản creator (admin)
  python -m tiktok auth <code>              # đổi mã trên trang callback.html lấy token, lưu DB
  python -m tiktok status                   # xem token còn hạn tới khi nào, scope đã cấp
  python -m tiktok search "áo khoác" "trắng" --max 700000 [--min 500000] [--sort units_sold] [-n 10]
"""
import argparse
import secrets
from urllib.parse import urlencode

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import OAuthToken
from providers.base import SearchQuery
from providers.tiktok import TikTokAffiliateProvider
from tiktok.client import TikTokClient
from tiktok.tokens import PROVIDER, exchange_code


def fmt_vnd(v):
    return f"{v:,.0f}đ".replace(",", ".") if v else "-"


def main() -> None:
    ap = argparse.ArgumentParser(prog="tiktok")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("auth-url")
    a = sub.add_parser("auth")
    a.add_argument("code")
    sub.add_parser("status")
    s = sub.add_parser("search")
    s.add_argument("keywords", nargs="+")
    s.add_argument("--min", type=int)
    s.add_argument("--max", type=int)
    s.add_argument("--sort", choices=["units_sold", "price", "commission"])
    s.add_argument("-n", type=int, default=10)
    args = ap.parse_args()

    init_db()  # tạo bảng oauth_tokens nếu chưa có

    if args.cmd == "auth-url":
        if not settings.tiktok_app_key:
            raise SystemExit("Thiếu TIKTOK_APP_KEY trong .env")
        q = urlencode({"app_key": settings.tiktok_app_key, "state": secrets.token_urlsafe(16)})
        print("Mở link sau, đăng nhập tài khoản TikTok có showcase và bấm Cho phép:\n")
        print(f"{settings.tiktok_creator_auth_url}?{q}\n")
        print("Sau đó copy mã trên trang callback và chạy: python -m tiktok auth <mã>  (mã hết hạn sau 30 phút)")
        return

    with SessionLocal() as session:
        if args.cmd == "auth":
            tok = exchange_code(session, TikTokClient(), args.code)
            print(f"OK. open_id={tok.open_id}, token hết hạn {tok.access_token_expires_at:%Y-%m-%d %H:%M}")
            print(f"Scope: {', '.join(tok.scopes) or '(không có)'}")
        elif args.cmd == "status":
            tok = session.get(OAuthToken, PROVIDER)
            if not tok:
                print("Chưa uỷ quyền.")
            else:
                print(f"open_id={tok.open_id} user_type={tok.user_type}")
                print(f"access_token hết hạn:  {tok.access_token_expires_at:%Y-%m-%d %H:%M}")
                print(f"refresh_token hết hạn: {tok.refresh_token_expires_at:%Y-%m-%d %H:%M}")
                print(f"Scope: {', '.join(tok.scopes)}")
        elif args.cmd == "search":
            q = SearchQuery(keywords=args.keywords, price_min=args.min, price_max=args.max,
                            sort=args.sort, limit=args.n)
            items = TikTokAffiliateProvider(session).search(q)
            if not items:
                print("Không có kết quả.")
            for i, p in enumerate(items, 1):
                disc = f" (-{p['discount_pct']}%)" if p["discount_pct"] else ""
                print(f"{i:>2}. {p['name'][:70]}")
                print(f"    {fmt_vnd(p['price'])}{disc} | đã bán {p['sold'] or '-'} | {p['shop_name'] or ''}")
                print(f"    {p['url']}")


if __name__ == "__main__":
    main()
