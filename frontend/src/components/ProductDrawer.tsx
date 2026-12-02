"use client";

import { useEffect, useState } from "react";
import { ChevronLeftIcon, ChevronRightIcon, CloseIcon } from "@/components/Icons";
import { soldText, Thumb } from "@/components/ProductCard";
import WatchButton from "@/components/WatchButton";
import { fetchProduct, formatDateTime, formatPrice, type ProductCard, type SizeInfo } from "@/lib/api";

function fitText(s: SizeInfo): string {
  return s.fit === "rộng" ? "Rộng (form rộng, boxy, oversize)" : s.fit === "ôm" ? "Ôm" : "Không ghi";
}

function sizeText(s: SizeInfo): string {
  const parts: string[] = [];
  if (s.weight_range) {
    const { min, max } = s.weight_range;
    parts.push(min && max ? `${min}–${max}kg` : max ? `dưới ${max}kg` : `trên ${min}kg`);
  }
  if (s.freesize) parts.push("Freesize");
  if (s.sizes?.length) parts.push(s.sizes.join(", "));
  if (s.bigsize) parts.push("có big size");
  return parts.join(" · ") || "Không ghi";
}

function genderText(s: SizeInfo): string {
  return s.for_gender === "unisex" ? "Nam, nữ (unisex)" : s.for_gender === "nam" ? "Nam" : s.for_gender === "nữ" ? "Nữ" : "Không ghi";
}

/** Khung chi tiết sản phẩm trượt ra từ bên phải khi bấm vào sản phẩm gợi ý. */
export default function ProductDrawer({
  products,
  current,
  onNavigate,
  onClose,
  onAsk,
  onDraft,
}: {
  products: ProductCard[];
  current: string;
  onNavigate: (ref: string) => void;
  onClose: () => void;
  onAsk: (text: string) => void;
  onDraft: (text: string) => void;
}) {
  const idx = Math.max(0, products.findIndex((p) => p.ref === current));
  const p = products[idx];
  const [updated, setUpdated] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") onNavigate(products[(idx + 1) % products.length].ref);
      if (e.key === "ArrowLeft") onNavigate(products[(idx - 1 + products.length) % products.length].ref);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [idx, products, onClose, onNavigate]);

  useEffect(() => {
    let alive = true;
    setUpdated(null);
    fetchProduct(p.platform, p.item_id)
      .then((d) => alive && setUpdated(d.last_crawled_at))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [p.platform, p.item_id]);

  const other = products.find((x) => x.ref !== p.ref)?.ref;
  const s = p.size_info ?? {};

  return (
    <>
      <div className="fixed inset-0 z-40 bg-[rgba(26,26,26,0.35)]" onClick={onClose} />
      <aside role="dialog" aria-modal="true" aria-labelledby="drawer-title" className="fixed bottom-0 right-0 top-0 z-50 flex w-[480px] flex-col bg-white shadow-[-12px_0_40px_rgba(0,0,0,0.16)]">
        <div className="flex items-center gap-2.5 border-b border-line px-4 py-3.5">
          <span className="ref-badge">{p.ref}</span>
          <span className="flex-1 text-sm font-semibold">Chi tiết sản phẩm</span>
          <button onClick={() => onNavigate(products[(idx - 1 + products.length) % products.length].ref)} aria-label="Sản phẩm trước" className="btn btn-secondary w-8 px-0">
            <ChevronLeftIcon size={16} />
          </button>
          <button onClick={() => onNavigate(products[(idx + 1) % products.length].ref)} aria-label="Sản phẩm sau" className="btn btn-secondary w-8 px-0">
            <ChevronRightIcon size={16} />
          </button>
          <button onClick={onClose} aria-label="Đóng" className="flex h-9 w-9 items-center justify-center rounded-lg hover:bg-soft">
            <CloseIcon />
          </button>
        </div>

        <div className="flex flex-1 flex-col gap-4 overflow-y-auto p-4">
          <Thumb p={p} className="aspect-square w-full rounded-2xl" />

          <div className="flex flex-col gap-2">
            <h2 id="drawer-title" className="text-[17px] font-semibold leading-snug">
              {p.name}
            </h2>
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="text-[22px] font-bold">{formatPrice(p)}</span>
              {p.price_max && p.price_max !== p.price && <span className="text-xs text-muted">Giá khác nhau theo phân loại</span>}
            </div>
            <div className="flex flex-wrap gap-1.5">
              {p.in_stock === true && <span className="tag !bg-ok-bg !text-ok">Còn hàng</span>}
              {p.in_stock === false && <span className="tag !bg-[#fdecea] !text-danger">Hết hàng</span>}
              <span className="tag">{soldText(p.sold)}</span>
              <span className="tag">TikTok Shop</span>
            </div>
          </div>

          <div className="flex items-start gap-2">
            <WatchButton platform={p.platform} itemId={p.item_id} label="long" className="flex-1 [&_button]:min-h-10" />
            <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-primary min-h-10 flex-1">
              Mua trên TikTok Shop ↗
            </a>
          </div>

          <section>
            <h3 className="mb-1 text-[13px] font-semibold">Thông tin</h3>
            <Row k="Shop" v={p.shop_name ?? "Không rõ"} />
            <Row k="Lượt bán" v={p.sold == null ? "Chưa có dữ liệu" : p.sold.toLocaleString("vi-VN")} />
            <Row k="Giá" v={formatPrice(p)} />
            <Row k="Giá cập nhật" v={updated ? formatDateTime(updated) : "…"} />
          </section>

          <section>
            <h3 className="mb-1 text-[13px] font-semibold">Đọc từ tên sản phẩm</h3>
            <Row k="Form" v={fitText(s)} />
            <Row k="Size ghi trong tên" v={sizeText(s)} />
            <Row k="Dành cho" v={genderText(s)} />
            <p className="mt-1.5 text-xs leading-relaxed text-muted">Màu, phân loại, bảng size và đánh giá của shop xem tại trang sản phẩm trên TikTok Shop.</p>
          </section>

          <section className="flex flex-col gap-2">
            <h3 className="text-[13px] font-semibold">Hỏi ClickBuy về mẫu này</h3>
            <div className="flex flex-wrap gap-1.5">
              <Chip onClick={() => onDraft(`Mình cao 1m70, nặng 60kg thì mặc size gì với ${p.ref}?`)}>Mình cao 1m70, 60kg mặc size gì?</Chip>
              <Chip onClick={() => onAsk(`Tìm mẫu tương tự ${p.ref} nhưng rẻ hơn`)}>Tìm mẫu tương tự rẻ hơn</Chip>
              {other && <Chip onClick={() => onAsk(`So sánh ${p.ref} với ${other}`)}>So sánh với {other}</Chip>}
            </div>
          </section>
        </div>
      </aside>
    </>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-4 border-t border-soft py-2.5 text-[13px]">
      <span className="text-muted">{k}</span>
      <span className="text-right font-medium">{v}</span>
    </div>
  );
}

function Chip({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className="inline-flex min-h-8 items-center rounded-full bg-soft px-3 text-[13px] font-medium hover:bg-line2">
      {children}
    </button>
  );
}
