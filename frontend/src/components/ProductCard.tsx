import { useState } from "react";
import WatchButton from "@/components/WatchButton";
import { formatPrice, type ProductCard as Card } from "@/lib/api";

export function soldText(sold: number | null): string {
  if (sold == null) return "Chưa có dữ liệu lượt bán";
  return sold === 0 ? "Chưa có lượt bán" : `Đã bán ${sold.toLocaleString("vi-VN")}`;
}

export function Thumb({ p, className = "" }: { p: { image_url: string | null; name: string }; className?: string }) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  return p.image_url && failedUrl !== p.image_url ? (
    // ảnh từ CDN của sàn; dùng <img> thường để không phụ thuộc cấu hình domain của next/image
    // eslint-disable-next-line @next/next/no-img-element
    <img src={p.image_url} alt="" loading="lazy" onError={() => setFailedUrl(p.image_url)} className={`object-cover ${className}`} />
  ) : (
    <div className={`thumb-empty flex items-center justify-center text-[10px] text-subtle ${className}`}>Không có ảnh</div>
  );
}

/** Bảng sản phẩm để so giá và lượt bán. */
export function ProductTable({ products, scope, highlight, onOpen }: { products: Card[]; scope: number; highlight: string | null; onOpen: (ref: string) => void }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full min-w-[530px] table-fixed border-collapse">
        <thead>
          <tr className="bg-soft text-left text-xs font-semibold text-muted">
            <th className="w-14 border-b border-line px-3 py-2">Mã</th>
            <th className="border-b border-line px-3 py-2">Sản phẩm</th>
            <th className="w-[112px] border-b border-line px-3 py-2">Giá</th>
            <th className="w-[76px] border-b border-line px-3 py-2">Đã bán</th>
            <th className="w-[112px] border-b border-line px-3 py-2">
              <span className="sr-only">Thao tác</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {products.map((p) => (
            <tr
              key={p.ref}
              id={`card-${scope}-${p.ref}`}
              className={`scroll-mt-24 align-middle text-xs relative lift-card ${highlight === `${scope}-${p.ref}` ? "product-highlight bg-pink" : "bg-white"}`}
            >
              <td className="border-b border-line px-3 py-2.5">
                <span className="ref-badge">{p.ref}</span>
              </td>
              <td className="border-b border-line px-3 py-2.5">
                <button onClick={() => onOpen(p.ref)} className="group flex w-full items-center gap-3 text-left" aria-label={`Xem chi tiết ${p.ref}`}>
                  <Thumb p={p} className="h-10 w-10 shrink-0 rounded-xl" />
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="line-clamp-2 font-medium leading-snug group-hover:underline" title={p.name}>
                      {p.name}
                    </span>
                    <span className="text-xs text-muted">
                      {p.shop_name ? `${p.shop_name} · ` : ""}TikTok Shop
                    </span>
                  </span>
                </button>
              </td>
              <td className="border-b border-line px-3 py-2.5 font-semibold">{formatPrice(p)}</td>
              <td className="border-b border-line px-3 py-2.5 text-muted">{p.sold == null ? "—" : p.sold.toLocaleString("vi-VN")}</td>
              <td className="border-b border-line px-3 py-2.5">
                <div className="flex items-center justify-end gap-1.5">
                  <WatchButton platform={p.platform} itemId={p.item_id} label="icon" />
                  <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-ink !px-2" aria-label={`Xem ${p.ref} trên TikTok Shop`}>
                    Xem ↗
                  </a>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Lưới kết quả với ảnh vuông và nhãn mã sản phẩm. */
export function ProductGrid({ products, scope, highlight, onOpen }: { products: Card[]; scope: number; highlight: string | null; onOpen: (ref: string) => void }) {
  const mostSold = Math.max(0, ...products.map((p) => p.sold ?? 0));

  return (
    <div className="catalog-grid">
      {products.map((p) => (
        <article
          key={p.ref}
          id={`card-${scope}-${p.ref}`}
          className={`card lift-card relative flex min-w-0 flex-col ${highlight === `${scope}-${p.ref}` ? "product-highlight" : ""}`}
        >
          <button onClick={() => onOpen(p.ref)} className="relative block aspect-square w-full rounded-t-[14px] border-b-2 border-ink bg-pink" aria-label={`Xem chi tiết ${p.ref}`}>
            <Thumb p={p} className="absolute inset-0 h-full w-full rounded-t-[14px]" />
            <span className="ref-badge absolute left-2.5 top-2.5 !text-lg">{p.ref}</span>
            {mostSold > 0 && p.sold === mostSold && (
              <span className="absolute bottom-2 right-2 rounded-full border-2 border-ink bg-primary px-2 py-0.5 text-[11px] font-bold text-white">Bán nhiều nhất nhóm</span>
            )}
          </button>
          <div className="flex flex-1 flex-col gap-1.5 px-3 pb-3 pt-2.5">
            <button onClick={() => onOpen(p.ref)} className="line-clamp-2 min-h-[2.7em] text-left text-[14px] font-semibold leading-[1.35] hover:underline" title={p.name}>
              {p.name}
            </button>
            <p className="line-clamp-1 text-xs text-muted" title={p.shop_name ?? undefined}>
              {p.shop_name ? `${p.shop_name} · ` : ""}{soldText(p.sold)}
            </p>
            <p className="font-display text-lg font-extrabold leading-snug tracking-tight [overflow-wrap:anywhere]">{formatPrice(p)}</p>
            <div className="mt-auto flex items-center gap-1.5 pt-1.5">
              <WatchButton platform={p.platform} itemId={p.item_id} label="icon" />
              <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-ink flex-1 !px-2" aria-label={`Xem ${p.ref} trên TikTok Shop`}>
                TikTok Shop ↗
              </a>
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}
