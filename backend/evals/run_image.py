"""Chạy Agent trên bộ ảnh kiểm thử và đo độ chính xác tìm-bằng-ảnh.

  python -m evals.run_image                    # cả 2 biến thể, toàn bộ SP
  python -m evals.run_image --variant original --limit 5 --tag thu-nhanh

Mỗi mẫu: gửi ảnh (không kèm chữ) cho Agent như người dùng thật, ghi lại 6 SP trả về.
Chỉ số:
  exact@6       — SP đúng (item_id đáp án) nằm trong 6 kết quả
  exact_rank    — vị trí của SP đúng (1..6) nếu có
  type_ok       — tỉ lệ kết quả đúng loại đồ kỳ vọng (vd "áo thun")
  gender_bad    — tỉ lệ kết quả ghi giới tính ngược với kỳ vọng
  latency       — thời gian 1 lượt hỏi (giây)
Kết quả: data/eval/results/<thời điểm>-<tag>.json  +  bảng tóm tắt in ra màn hình (markdown).
"""
from __future__ import annotations

import argparse
import base64
import json
import statistics
import time
from datetime import datetime

from agent.agent import ShoppingAgent
from agent.images import prepare_image
from agent.llm import make_client
from agent.ranking import gender_conflict, term_in
from agent.tools import ToolBox
from app.config import settings
from app.db import SessionLocal, init_db
from providers.accesstrade import AccessTradeTikTokProvider

SET_DIR = settings.path("data/eval/image_set")
RESULTS_DIR = settings.path("data/eval/results")


def run_one(session, item: dict, variant: str) -> dict:
    raw = (SET_DIR / item["files"][variant]).read_bytes()
    image_url = prepare_image(raw)   # đi qua đúng bước xử lý ảnh như API
    agent = ShoppingAgent(make_client(), ToolBox([AccessTradeTikTokProvider(session, max_pages=2)]))
    t0 = time.time()
    try:
        reply = agent.ask("", image_url=image_url)
        error = None
    except Exception as e:  # ghi lại lỗi, không dừng cả bộ đánh giá
        reply, error = None, f"{type(e).__name__}: {e}"[:300]
    latency = round(time.time() - t0, 2)
    products = reply.products if reply else []
    ids = [p["item_id"] for p in products]
    rank = ids.index(item["item_id"]) + 1 if item["item_id"] in ids else None
    names = [p["name"] for p in products]
    return {
        "item_id": item["item_id"], "variant": variant, "group": item["group_keyword"],
        "expected_type": item["expected_type"], "expected_gender": item["expected_gender"],
        "exact_rank": rank, "n_results": len(products),
        "type_ok": sum(term_in(item["expected_type"], n) for n in names) / len(names) if names else 0.0,
        "gender_bad": (sum(gender_conflict(n, item["expected_gender"]) for n in names) / len(names)
                       if names else 0.0),
        "latency": latency, "model": reply.model if reply else None,
        "tool_args": [c["arguments"] for c in (reply.tool_calls if reply else [])],
        "answer": reply.text if reply else None, "result_names": names, "error": error,
    }


def summarize(rows: list[dict]) -> str:
    def block(rs, label):
        ok = [r for r in rs if not r["error"]]
        if not ok:
            return f"| {label} | {len(rs)} | – | – | – | – | – | {len(rs)} |"
        exact = sum(r["exact_rank"] is not None for r in ok)
        ranks = [r["exact_rank"] for r in ok if r["exact_rank"]]
        return (f"| {label} | {len(rs)} | {exact}/{len(ok)} ({exact / len(ok):.0%}) | "
                f"{statistics.mean(ranks):.1f} | " if ranks else
                f"| {label} | {len(rs)} | 0/{len(ok)} (0%) | – | ") + (
            f"{statistics.mean(r['type_ok'] for r in ok):.0%} | {statistics.mean(r['gender_bad'] for r in ok):.0%} | "
            f"{statistics.median(r['latency'] for r in ok):.1f}s | {len(rs) - len(ok)} |")
    lines = ["| Biến thể | Mẫu | Tìm ra đúng SP (top 6) | Hạng TB khi tìm ra | Đúng loại đồ | Sai giới tính | Thời gian (trung vị) | Lỗi |",
             "|---|---|---|---|---|---|---|---|"]
    for v in sorted({r["variant"] for r in rows}):
        lines.append(block([r for r in rows if r["variant"] == v], v))
    lines.append(block(rows, "**Tổng**"))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(prog="evals.run_image")
    ap.add_argument("--variant", choices=["original", "photo", "all"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="chỉ chạy N SP đầu (thử nhanh)")
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--rescore", nargs="+", metavar="FILE",
                    help="chấm lại file kết quả cũ bằng quy tắc hiện tại (không gọi API/LLM) để so sánh công bằng")
    args = ap.parse_args()
    if args.rescore:
        for f in args.rescore:
            d = json.loads(open(f).read())
            for r in d["rows"]:
                names = r["result_names"]
                r["type_ok"] = sum(term_in(r["expected_type"], n) for n in names) / len(names) if names else 0.0
                r["gender_bad"] = (sum(gender_conflict(n, r["expected_gender"]) for n in names) / len(names)
                                   if names else 0.0)
            print(f"\n### {d['tag']}\n" + summarize(d["rows"]))
        return

    manifest = json.loads((SET_DIR / "manifest.json").read_text())
    items = manifest["items"][: args.limit or None]
    variants = ["original", "photo"] if args.variant == "all" else [args.variant]
    init_db()
    rows = []
    with SessionLocal() as session:
        for i, item in enumerate(items, 1):
            for v in variants:
                r = run_one(session, item, v)
                rows.append(r)
                mark = f"ĐÚNG #{r['exact_rank']}" if r["exact_rank"] else ("LỖI" if r["error"] else "không có")
                print(f"[{i:>2}/{len(items)}] {v:<8} {item['group_keyword']:<15} {mark:<9} "
                      f"loại {r['type_ok']:.0%} · {r['latency']:.1f}s · {item['name'][:40]}", flush=True)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now():%Y%m%d-%H%M}-{args.tag}.json"
    table = summarize(rows)
    out.write_text(json.dumps({"tag": args.tag, "created_at": datetime.now().isoformat(),
                               "llm_model": settings.llm_model, "summary_markdown": table, "rows": rows},
                              ensure_ascii=False, indent=2))
    print("\n" + table + f"\n\nChi tiết: {out}")


if __name__ == "__main__":
    main()
