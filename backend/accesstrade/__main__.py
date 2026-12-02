"""CLI tìm sản phẩm TikTok Shop qua AccessTrade.

  python -m accesstrade search "áo khoác" "trắng" --max 700000 [--min 300000] [--sort units_sold] [-n 10] [--no-save]
"""
import argparse

from accesstrade.client import SORT_FIELDS
from app.db import SessionLocal, init_db
from providers.accesstrade import AccessTradeTikTokProvider
from providers.base import SearchQuery


def fmt_vnd(v):
    return f"{v:,.0f}đ".replace(",", ".") if v else "-"


def main() -> None:
    ap = argparse.ArgumentParser(prog="accesstrade")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("keywords", nargs="+")
    s.add_argument("--min", type=int)
    s.add_argument("--max", type=int)
    s.add_argument("--sort", choices=[k for k in SORT_FIELDS if k])
    s.add_argument("-n", type=int, default=10)
    s.add_argument("--no-save", action="store_true", help="không lưu vào DB")
    args = ap.parse_args()

    q = SearchQuery(keywords=args.keywords, price_min=args.min, price_max=args.max,
                    sort=args.sort, limit=args.n)
    if args.no_save:
        items = AccessTradeTikTokProvider().search(q)
    else:
        init_db()
        with SessionLocal() as session:
            items = AccessTradeTikTokProvider(session).search(q)

    if not items:
        print("Không có kết quả trong ngân sách.")
    for i, p in enumerate(items, 1):
        hi = p.get("price_max")
        price = fmt_vnd(p["price"]) + (f" – {fmt_vnd(hi)}" if hi and hi != p["price"] else "")
        disc = f" (-{p['discount_pct']}%)" if p["discount_pct"] else ""
        print(f"{i:>2}. {p['name'][:75]}")
        print(f"    {price}{disc} | đã bán {p['sold'] or 0:,} | {p['shop_name'] or ''}".replace(",", "."))
        print(f"    {p['url']}")


if __name__ == "__main__":
    main()
