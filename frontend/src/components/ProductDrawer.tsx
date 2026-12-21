"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowLeftIcon, ChevronLeftIcon, ChevronRightIcon } from "@/components/Icons";
import { Thumb } from "@/components/ProductCard";
import SizeAssist from "@/components/SizeAssist";
import WatchButton from "@/components/WatchButton";
import { fetchProduct, formatDateTime, formatPrice, type ProductCard, type SizeAdvice, type SizeInfo } from "@/lib/api";

function genderText(s: SizeInfo): string {
  return s.for_gender === "unisex" ? "Nam, nữ (unisex)" : s.for_gender === "nam" ? "Nam" : s.for_gender === "nữ" ? "Nữ" : "Không ghi";
}

/** Chi tiết thay lưới sản phẩm, giữ cuộc trò chuyện ở cột trái. */
export default function ProductDrawer({
  products,
  current,
  onNavigate,
  onClose,
  onAsk,
  onDraft,
  size,
  chart,
  busyChart,
  busy,
  onChart,
}: {
  products: ProductCard[];
  current: string;
  onNavigate: (ref: string) => void;
  onClose: () => void;
  onAsk: (text: string) => void;
  onDraft: (text: string) => void;
  /** kết quả tư vấn size gần nhất của sản phẩm đang xem */
  size: SizeAdvice | null;
  /** ảnh bảng size đã gửi cho sản phẩm đang xem */
  chart: string | null;
  busyChart: boolean;
  busy: boolean;
  /** gửi ảnh bảng size mà không đóng khung chi tiết */
  onChart: (image: string) => void;
}) {
  const idx = Math.max(0, products.findIndex((p) => p.ref === current));
  const p = products[idx];
  const [updated, setUpdated] = useState<string | null>(null);
  const panel = useRef<HTMLElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (panel.current) panel.current.scrollTop = 0;
    heading.current?.focus({ preventScroll: true });
  }, [current]);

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
    <section
      ref={panel}
      aria-labelledby="product-title"
      className="min-w-0 overflow-y-auto overscroll-contain px-7 pb-10 pt-5"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <button onClick={onClose} className="btn btn-secondary">
          <ArrowLeftIcon size={16} />
          Quay lại {products.length} mẫu
        </button>
        {products.length > 1 && (
          <div className="flex items-center gap-2">
            <button onClick={() => onNavigate(products[(idx - 1 + products.length) % products.length].ref)} aria-label="Sản phẩm trước" className="btn btn-secondary w-9 !px-0">
              <ChevronLeftIcon size={16} />
            </button>
            <button onClick={() => onNavigate(products[(idx + 1) % products.length].ref)} aria-label="Sản phẩm sau" className="btn btn-secondary w-9 !px-0">
              <ChevronRightIcon size={16} />
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 min-[1280px]:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] items-start gap-x-5 gap-y-5">
        <div className="card relative overflow-hidden shadow-stamp">
          <Thumb p={p} className="aspect-square w-full" />
          <span className="ref-badge absolute left-2.5 top-2.5 !text-lg">{p.ref}</span>
        </div>

        <div className="flex min-w-0 flex-col gap-3">
          <h1 ref={heading} tabIndex={-1} id="product-title" className="break-words font-display text-[26px] font-extrabold leading-tight tracking-tight focus:outline-none">
            {p.name}
          </h1>
          <div className="flex flex-wrap items-baseline gap-1.5">
            <span className="font-display text-[clamp(24px,2.4vw,38px)] font-black leading-tight tracking-tight">{formatPrice(p)}</span>
            {p.price_max && p.price_max !== p.price && <span className="text-xs text-muted">Tuỳ phân loại</span>}
          </div>
          {(p.in_stock === true || p.in_stock === false) && (
            <div>
              {p.in_stock ? <span className="tag !bg-ok-bg text-ok">Còn hàng</span> : <span className="tag !bg-pink text-danger">Hết hàng</span>}
            </div>
          )}
          <div className="flex flex-wrap items-start gap-2">
            <WatchButton platform={p.platform} itemId={p.item_id} label="long" className="flex-1 [&_button]:min-h-10" />
            <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-ink min-h-10 flex-1">
              Mua trên TikTok Shop ↗
            </a>
          </div>
          <dl aria-label="Thông tin sản phẩm" className="card grid grid-cols-2 overflow-hidden">
            <Row k="Shop" v={p.shop_name ?? "Không rõ"} />
            <Row k="Lượt bán" v={p.sold == null ? "Chưa có dữ liệu" : p.sold.toLocaleString("vi-VN")} />
            <Row k="Giới tính" v={genderText(s)} />
            <Row k="Giá cập nhật" v={updated ? formatDateTime(updated) : "Chưa có thời điểm cập nhật"} />
          </dl>
        </div>

        <div className="min-[1280px]:col-span-2">
          <SizeAssist key={p.ref} refCode={p.ref} size={size} chart={chart} busy={busyChart} disabled={busy} onSend={onChart} />
        </div>

        <section className="min-[1280px]:col-span-2 flex flex-col gap-2.5">
          <h2 className="font-display text-xl font-extrabold">Hỏi ClickBuy về mẫu này</h2>
          <div className="flex flex-wrap gap-2">
            <button onClick={() => onDraft(`Mình nên mặc size gì với ${p.ref}?`)} disabled={busy} className="btn btn-secondary">Mình nên mặc size gì?</button>
            <button onClick={() => onAsk(`Tìm mẫu tương tự ${p.ref} nhưng rẻ hơn`)} disabled={busy} className="btn btn-secondary">Tìm mẫu tương tự rẻ hơn</button>
            {other && <button onClick={() => onAsk(`So sánh ${p.ref} với ${other}`)} disabled={busy} className="btn btn-secondary">So sánh với {other}</button>}
          </div>
        </section>
      </div>
    </section>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="min-w-0 border-line px-3 py-2.5 text-[13px] odd:border-r [&:nth-child(-n+2)]:border-b">
      <dt className="text-xs text-muted">{k}</dt>
      <dd className="break-words font-semibold">{v}</dd>
    </div>
  );
}
