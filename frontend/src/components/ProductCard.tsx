import WatchButton from "@/components/WatchButton";
import { formatPrice, type ProductCard as Card } from "@/lib/api";

export function soldText(sold: number | null): string {
  if (sold == null) return "Chưa có dữ liệu lượt bán";
  return sold === 0 ? "Chưa có lượt bán" : `Đã bán ${sold.toLocaleString("vi-VN")}`;
}

export function Thumb({ p, className = "" }: { p: { image_url: string | null; name: string }; className?: string }) {
  return p.image_url ? (
    // ảnh từ CDN của sàn; dùng <img> thường để không phụ thuộc cấu hình domain của next/image
    // eslint-disable-next-line @next/next/no-img-element
    <img src={p.image_url} alt="" loading="lazy" className={`object-cover ${className}`} />
  ) : (
    <div className={`thumb-empty flex items-center justify-center text-[10px] text-subtle ${className}`}>Không có ảnh</div>
  );
}

/** Bảng sản phẩm gợi ý (mặc định): dễ so giá và lượt bán. */
export function ProductTable({ products, scope, highlight, onOpen }: { products: Card[]; scope: number; highlight: string | null; onOpen: (ref: string) => void }) {
  return (
    <table className="w-full table-fixed border-collapse">
      <thead>
        <tr className="bg-[#fafafa] text-left text-xs font-semibold text-muted">
          <th className="w-14 border-b border-line px-3 py-2">Mã</th>
          <th className="border-b border-line px-3 py-2">Sản phẩm</th>
          <th className="w-[124px] border-b border-line px-3 py-2">Giá</th>
          <th className="w-[76px] border-b border-line px-3 py-2">Đã bán</th>
          <th className="w-[124px] border-b border-line px-3 py-2">
            <span className="sr-only">Thao tác</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {products.map((p) => (
          <tr
            key={p.ref}
            id={`card-${scope}-${p.ref}`}
            className={`scroll-mt-24 align-middle text-[13px] relative transition duration-150 hover:z-10 hover:-translate-y-0.5 hover:bg-white hover:shadow-[0_10px_28px_rgba(0,0,0,0.14)] ${highlight === `${scope}-${p.ref}` ? "bg-soft" : "bg-white"}`}
          >
            <td className="border-b border-line px-3 py-2.5">
              <span className="ref-badge">{p.ref}</span>
            </td>
            <td className="border-b border-line px-3 py-2.5">
              <button onClick={() => onOpen(p.ref)} className="group flex w-full items-center gap-3 text-left" aria-label={`Xem chi tiết ${p.ref}`}>
                <Thumb p={p} className="h-12 w-12 shrink-0 rounded-xl" />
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
                <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-primary">
                  Xem ↗
                </a>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Lưới thẻ sản phẩm. */
export function ProductGrid({ products, scope, highlight, onOpen }: { products: Card[]; scope: number; highlight: string | null; onOpen: (ref: string) => void }) {
  return (
    <div className="grid grid-cols-3 gap-3 px-4 pb-4 pt-1">
      {products.map((p) => (
        <article
          key={p.ref}
          id={`card-${scope}-${p.ref}`}
          className={`relative flex scroll-mt-24 flex-col overflow-hidden rounded-2xl border bg-white transition duration-150 hover:z-10 hover:-translate-y-1.5 hover:shadow-[0_16px_36px_rgba(0,0,0,0.16)] ${highlight === `${scope}-${p.ref}` ? "border-ink" : "border-line"}`}
        >
          <button onClick={() => onOpen(p.ref)} className="group flex flex-col text-left" aria-label={`Xem chi tiết ${p.ref}`}>
            <span className="relative block aspect-[4/3] w-full overflow-hidden">
              <Thumb p={p} className="absolute inset-0 h-full w-full" />
              <span className="ref-badge absolute left-2 top-2">{p.ref}</span>
            </span>
            <span className="mx-3 mt-2.5 line-clamp-2 h-9 text-[13px] font-medium leading-snug group-hover:underline" title={p.name}>
              {p.name}
            </span>
          </button>
          <div className="flex flex-1 flex-col gap-1 px-3 pb-3 pt-1">
            <span className="text-sm font-bold">{formatPrice(p)}</span>
            <span className="line-clamp-1 text-xs text-muted" title={p.shop_name ?? undefined}>
              {soldText(p.sold)}
              {p.shop_name ? ` · ${p.shop_name}` : ""}
            </span>
            <div className="mt-auto flex items-start gap-1.5 pt-1.5">
              <WatchButton platform={p.platform} itemId={p.item_id} className="flex-1" />
              <a href={p.url} target="_blank" rel="noopener noreferrer" className="btn btn-primary">
                Xem ↗
              </a>
            </div>
          </div>
        </article>
      ))}
    </div>
  );
}
