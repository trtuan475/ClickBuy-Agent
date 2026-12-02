"""CLI chat với Agent.

  python -m agent chat                      # hội thoại nhiều lượt (gõ 'exit' để thoát)
  python -m agent ask "áo khoác trắng 700k"  # hỏi 1 câu
  thêm --debug để xem tool LLM đã gọi
"""
import argparse

from accesstrade.client import AccessTradeAPIError
from agent.agent import ShoppingAgent
from agent.llm import make_client
from agent.tools import ToolBox, fmt_vnd
from app.db import SessionLocal, init_db
from providers.accesstrade import AccessTradeTikTokProvider


def build_agent(session) -> ShoppingAgent:
    providers = [AccessTradeTikTokProvider(session, max_pages=2)]
    return ShoppingAgent(make_client(), ToolBox(providers))


def show(reply, debug: bool) -> None:
    if debug:
        for c in reply.tool_calls:
            print(f"  [tool] {c['name']}({c['arguments']}) -> found={c['found']} error={c['error']}")
        print(f"  [model] {reply.model}")
    print(reply.text, "\n")
    for p in reply.products:   # in thẻ sản phẩm (trên web là bảng/lưới sản phẩm)
        print(format_card(p))
    if reply.products:
        print()


def format_card(p: dict) -> str:
    hi = p.get("price_max")
    price = fmt_vnd(p["price"]) + (f" – {fmt_vnd(hi)}" if hi and hi != p["price"] else "")
    sold = f"{p['sold']:,}".replace(",", ".") if p.get("sold") else "0"
    sold_txt = f"đã bán {sold}" if p.get("sold") is not None else "chưa có lượt bán"
    return (f"[{p['ref']}] ({p['platform']}) {p['name'][:75]}\n"
            f"     {price} · {sold_txt} · {p.get('shop_name') or ''}\n"
            f"     {p['url']}")


def main() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--debug", action="store_true", help="in ra các tool LLM đã gọi")
    ap = argparse.ArgumentParser(prog="agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("chat", parents=[common])
    a = sub.add_parser("ask", parents=[common])
    a.add_argument("question")
    args = ap.parse_args()

    init_db()
    with SessionLocal() as session:
        agent = build_agent(session)
        if args.cmd == "ask":
            show(agent.ask(args.question), args.debug)
            return
        print("ClickBuy Agent — hỏi gì cũng được (vd: áo khoác trắng 700k). Gõ 'exit' để thoát.\n")
        while True:
            try:
                q = input("Bạn: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if q.lower() in {"exit", "quit", "thoát"}:
                break
            if q:
                try:
                    print("Agent:", end=" ")
                    show(agent.ask(q), args.debug)
                except AccessTradeAPIError as e:
                    print(f"Lỗi nguồn dữ liệu: {e}\n")


if __name__ == "__main__":
    main()
