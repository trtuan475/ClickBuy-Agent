"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";
import { TrendIcon } from "@/components/Icons";
import { Thumb } from "@/components/ProductCard";
import { fetchProduct, formatDateTime, formatVnd, type PricePoint, type WatchItem } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/** Điều kiện báo đã đạt chưa (cùng quy tắc với job alerts ở backend). */
function reached(w: WatchItem): boolean {
  if (w.target_price && w.price <= w.target_price) return true;
  return w.price_at_add > 0 && ((w.price_at_add - w.price) / w.price_at_add) * 100 >= w.min_drop_pct;
}

/** Mức giá mà từ đó trở xuống thì ClickBuy gửi email (giá mục tiêu hoặc mức giảm %, lấy mức nào đạt trước). */
function alertPrice(w: WatchItem): number {
  const byDrop = Math.round(w.price_at_add * (1 - w.min_drop_pct / 100));
  return Math.max(w.target_price ?? 0, byDrop);
}

function ruleText(w: WatchItem): string {
  return w.target_price ? `≤ ${formatVnd(w.target_price)} hoặc giảm ≥ ${w.min_drop_pct}%` : `Giảm ≥ ${w.min_drop_pct}%`;
}

export default function Watchlist() {
  const { ready, email, items, itemsError, requireLogin, reloadItems } = useAuth();
  const [tab, setTab] = useState<"all" | "hit">("all");
  const [sel, setSel] = useState<number | null>(null);

  // ?item=<id> (từ ô tìm ở thanh trên) -> chọn sẵn dòng đó
  useEffect(() => {
    const id = Number(new URLSearchParams(window.location.search).get("item"));
    if (id) setSel(id);
  }, []);
  useEffect(() => {
    if (items?.length && !items.some((w) => w.id === sel)) setSel(items[0].id);
  }, [items, sel]);

  const hits = useMemo(() => (items ?? []).filter(reached), [items]);
  const rows = tab === "all" ? items ?? [] : hits;
  const current = items?.find((w) => w.id === sel);
  const lastCheck = items?.length ? items.map((w) => w.last_checked_at).sort().at(-1)! : null;

  return (
    <main className="px-8 py-6">
      <div className="mx-auto flex max-w-[1120px] flex-col gap-4">
        <div className="flex items-center gap-3">
          <div className="flex flex-1 flex-col gap-0.5">
            <h1 className="font-display text-[32px] font-extrabold tracking-tight">Theo dõi giá</h1>
            <p className="text-[13px] text-muted">
              Giá cập nhật mỗi ngày. Khi chạm mức bạn đặt, ClickBuy gửi email tới {email ?? "bạn"}.
            </p>
          </div>
          <Link href="/" className="btn btn-primary">
            Tìm thêm sản phẩm
          </Link>
        </div>

        {!ready ? null : !email ? (
          <Empty title="Đăng nhập để theo dõi giá" text="Lưu sản phẩm, đặt mức giá mong muốn và nhận email khi giá giảm.">
            <button onClick={() => requireLogin()} className="btn btn-primary">
              Đăng nhập
            </button>
          </Empty>
        ) : itemsError ? (
          <Empty title="Không tải được danh sách" text={itemsError}>
            <button onClick={reloadItems} className="btn btn-secondary">
              Thử lại
            </button>
          </Empty>
        ) : items === null ? (
          <p className="text-[13px] text-muted" role="status">
            Đang tải…
          </p>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-4">
              <Metric label="Đang theo dõi" value={String(items.length)} />
              <Metric label="Đã đạt mức" value={String(hits.length)} />
              <Metric label="Cập nhật gần nhất" value={lastCheck ? formatDateTime(lastCheck) : "—"} />
            </div>

            <section aria-label="Danh sách theo dõi" className="card overflow-hidden">
              <div role="tablist" aria-label="Lọc danh sách" className="flex gap-1 p-2">
                <Tab on={tab === "all"} onClick={() => setTab("all")} n={items.length}>
                  Tất cả
                </Tab>
                <Tab on={tab === "hit"} onClick={() => setTab("hit")} n={hits.length}>
                  Đã đạt mức
                </Tab>
              </div>
              {rows.length === 0 ? (
                <Blank
                  title={tab === "all" ? "Chưa theo dõi sản phẩm nào" : "Chưa có sản phẩm nào đạt mức"}
                  text={
                    tab === "all"
                      ? "Tìm sản phẩm rồi bấm “Theo dõi” ở sản phẩm bạn thích."
                      : "Khi giá chạm mức bạn đặt, sản phẩm sẽ hiện ở đây và bạn nhận được email."
                  }
                />
              ) : (
                <table className="w-full border-collapse">
                  <thead>
                    <tr className="bg-soft text-left text-xs font-semibold text-muted">
                      <th className="border-b border-line px-3 py-2">Sản phẩm</th>
                      <th className="w-32 border-b border-line px-3 py-2">Giá hiện tại</th>
                      <th className="w-32 border-b border-line px-3 py-2">Lúc theo dõi</th>
                      <th className="w-24 border-b border-line px-3 py-2">Thay đổi</th>
                      <th className="w-52 border-b border-line px-3 py-2">Báo khi</th>
                      <th className="w-36 border-b border-line px-3 py-2">Trạng thái</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((w) => (
                      <tr
                        key={w.id}
                        onClick={() => setSel(w.id)}
                        aria-selected={w.id === sel}
                        className={`cursor-pointer text-[13px] ${w.id === sel ? "bg-soft2 shadow-[inset_3px_0_0_var(--primary)]" : "hover:bg-[#fafafa]"}`}
                      >
                        <td className="border-b border-line px-3 py-3">
                          <div className="flex items-center gap-3">
                            <Thumb p={w} className="h-11 w-11 shrink-0 rounded-xl" />
                            <div className="flex min-w-0 flex-col gap-0.5">
                              <span className="line-clamp-1 font-medium" title={w.name}>
                                {w.name}
                              </span>
                              <span className="text-xs text-muted">Cập nhật {formatDateTime(w.last_checked_at)}</span>
                            </div>
                          </div>
                        </td>
                        <td className="border-b border-line px-3 py-3 font-semibold">{formatVnd(w.price)}</td>
                        <td className="border-b border-line px-3 py-3 text-muted">{formatVnd(w.price_at_add)}</td>
                        <td className="border-b border-line px-3 py-3">
                          <Change pct={w.change_pct} />
                        </td>
                        <td className="border-b border-line px-3 py-3">{ruleText(w)}</td>
                        <td className="border-b border-line px-3 py-3">
                          {reached(w) ? (
                            <span className="inline-flex items-center whitespace-nowrap rounded-xl bg-ok px-2.5 py-[3px] text-xs font-semibold text-white">Đã đạt mức</span>
                          ) : (
                            <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-xl bg-ok-bg px-2.5 py-[3px] text-xs font-medium text-ok">
                              <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-ok" />
                              Đang theo dõi
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>

            {current && <Detail key={current.id} w={current} />}
          </>
        )}
      </div>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="card flex flex-col gap-1 px-5 py-[18px]">
      <span className="text-xs font-medium text-muted">{label}</span>
      <span className="font-display text-[32px] font-extrabold tracking-tight">{value}</span>
    </div>
  );
}

function Tab({ on, onClick, n, children }: { on: boolean; onClick: () => void; n: number; children: React.ReactNode }) {
  return (
    <button
      role="tab"
      aria-selected={on}
      onClick={onClick}
      className={`inline-flex min-h-[34px] items-center gap-1.5 rounded-full px-3.5 text-[13px] font-semibold ${on ? "bg-line2" : "hover:bg-soft"}`}
    >
      {children} <span className="text-muted">{n}</span>
    </button>
  );
}

function Change({ pct }: { pct: number }) {
  if (pct === 0) return <span className="tag">0%</span>;
  const down = pct < 0;
  return (
    <span className={`inline-flex items-center rounded-xl px-2.5 py-[3px] text-xs font-semibold ${down ? "bg-ok-bg text-ok" : "bg-[#fdecea] text-danger"}`}>
      {down ? "▼" : "▲"} {Math.abs(pct).toLocaleString("vi-VN")}%
    </span>
  );
}

function Empty({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <div className="card">
      <Blank title={title} text={text}>
        {children}
      </Blank>
    </div>
  );
}

function Blank({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2.5 px-4 pb-12 pt-10 text-center">
      <span className="flex h-[72px] w-[72px] items-center justify-center rounded-full bg-soft">
        <TrendIcon size={34} strokeWidth={2.2} />
      </span>
      <span className="text-[15px] font-semibold">{title}</span>
      <span className="max-w-[380px] text-[13px] leading-relaxed text-muted">{text}</span>
      {children && <div className="mt-2">{children}</div>}
    </div>
  );
}

function Detail({ w }: { w: WatchItem }) {
  const { updateWatch, unwatch } = useAuth();
  const [history, setHistory] = useState<PricePoint[] | null>(null);
  const [historyError, setHistoryError] = useState(false);
  const [target, setTarget] = useState(w.target_price ? String(w.target_price) : "");
  const [drop, setDrop] = useState(String(w.min_drop_pct));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; error?: boolean } | null>(null);

  useEffect(() => {
    let alive = true;
    fetchProduct(w.platform, w.item_id)
      .then((d) => alive && setHistory(d.price_history))
      .catch(() => alive && setHistoryError(true));
    return () => {
      alive = false;
    };
  }, [w.platform, w.item_id]);

  const targetNum = target.trim() ? Number(target.replace(/\D/g, "")) : null;
  const dropNum = Number(drop);
  const dirty = targetNum !== w.target_price || dropNum !== w.min_drop_pct;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (targetNum !== null && !(targetNum > 0)) return setMsg({ text: "Giá mục tiêu phải lớn hơn 0.", error: true });
    if (!(dropNum >= 1 && dropNum <= 90)) return setMsg({ text: "Mức giảm phải từ 1% đến 90%.", error: true });
    setBusy(true);
    setMsg(null);
    try {
      await updateWatch(w.id, { target_price: targetNum, min_drop_pct: dropNum });
      setMsg({ text: "Đã lưu." });
    } catch (err) {
      setMsg({ text: err instanceof Error ? err.message : "Không lưu được", error: true });
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Bỏ theo dõi “${w.name}”?`)) return;
    setBusy(true);
    try {
      await unwatch(w.id);
    } catch (err) {
      setMsg({ text: err instanceof Error ? err.message : "Không xoá được", error: true });
      setBusy(false);
    }
  }

  return (
    <section aria-label="Chi tiết sản phẩm theo dõi" className="card grid grid-cols-[minmax(0,3fr)_minmax(260px,2fr)] gap-5 p-4">
      <div className="flex min-w-0 flex-col gap-2.5">
        <div className="flex items-center justify-between gap-3">
          <h2 className="truncate text-sm font-semibold" title={w.name}>
            Lịch sử giá · {w.name}
          </h2>
          {history && history.length > 0 && <span className="shrink-0 text-xs text-muted">{history.length} lần ghi giá</span>}
        </div>
        <div className="rounded-2xl border border-line bg-[#fafafa] p-3.5">
          {historyError ? (
            <p className="py-10 text-center text-[13px] text-muted">Không tải được lịch sử giá.</p>
          ) : history === null ? (
            <p className="py-10 text-center text-[13px] text-muted">Đang tải…</p>
          ) : (
            <PriceChart points={history} threshold={alertPrice(w)} />
          )}
        </div>
      </div>

      <form onSubmit={save} className="flex flex-col gap-3 border-l border-line pl-5">
        <h2 className="text-sm font-semibold">Điều kiện báo giá</h2>
        <label className="flex flex-col gap-1 text-[13px] font-medium">
          Báo khi giá ≤ (đ)
          <input
            inputMode="numeric"
            placeholder="Không đặt"
            value={target ? Number(target.replace(/\D/g, "") || 0).toLocaleString("vi-VN") : ""}
            onChange={(e) => setTarget(e.target.value.replace(/\D/g, ""))}
            className="field"
          />
        </label>
        <label className="flex flex-col gap-1 text-[13px] font-medium">
          Hoặc khi giảm ≥ (%)
          <input type="number" min={1} max={90} value={drop} onChange={(e) => setDrop(e.target.value)} className="field" />
          <span className="text-xs font-normal text-muted">So với giá lúc bạn bắt đầu theo dõi ({formatVnd(w.price_at_add)}).</span>
        </label>
        <div className="mt-1 flex items-center gap-2">
          <button type="submit" disabled={busy || !dirty} className="btn btn-primary">
            Lưu
          </button>
          <a href={w.url} target="_blank" rel="noopener noreferrer" className="btn btn-secondary">
            Xem sản phẩm ↗
          </a>
          <span className="flex-1" />
          <button type="button" onClick={remove} disabled={busy} className="btn px-1.5 text-[#8e1f0b] hover:underline">
            Bỏ theo dõi
          </button>
        </div>
        {msg && <p className={`text-xs ${msg.error ? "text-danger" : "text-muted"}`}>{msg.text}</p>}
      </form>
    </section>
  );
}

/** Biểu đồ giá: đoạn cao hơn mức báo màu đỏ, bằng hoặc thấp hơn màu xanh; đường gạch là mức báo. */
function PriceChart({ points, threshold }: { points: PricePoint[]; threshold: number }) {
  const id = useId().replace(/:/g, "");
  const W = 600;
  const H = 150;
  const PAD = 12;
  if (points.length === 0) return <p className="py-10 text-center text-[13px] text-muted">Chưa có dữ liệu giá.</p>;

  const prices = points.map((p) => p.price);
  let lo = Math.min(...prices, threshold);
  let hi = Math.max(...prices, threshold);
  if (hi === lo) {
    lo -= lo * 0.05 || 1;
    hi += hi * 0.05 || 1;
  }
  const t0 = new Date(points[0].recorded_at).getTime();
  const t1 = new Date(points[points.length - 1].recorded_at).getTime();
  const x = (t: string) => (points.length === 1 || t1 === t0 ? W : ((new Date(t).getTime() - t0) / (t1 - t0)) * W);
  const y = (v: number) => PAD + ((hi - v) / (hi - lo)) * (H - 2 * PAD);
  // 1 điểm -> kéo thành đoạn ngang để vẫn thấy màu
  const pts = (points.length === 1 ? [{ ...points[0], recorded_at: "" }, points[0]] : points)
    .map((p, i) => `${points.length === 1 ? (i === 0 ? 0 : W) : x(p.recorded_at)},${y(p.price)}`)
    .join(" ");
  const ty = y(threshold);
  const last = points[points.length - 1];
  const lastAbove = last.price > threshold;

  return (
    <div className="flex flex-col gap-2">
      <svg role="img" aria-label="Biểu đồ lịch sử giá" width="100%" height={H} viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="overflow-visible">
        <defs>
          <clipPath id={`above-${id}`}>
            <rect x="-10" y="-10" width={W + 20} height={ty + 10} />
          </clipPath>
          <clipPath id={`below-${id}`}>
            <rect x="-10" y={ty} width={W + 20} height={H - ty + 10} />
          </clipPath>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => (
          <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} stroke="#ebebeb" vectorEffect="non-scaling-stroke" />
        ))}
        <line x1="0" x2={W} y1={ty} y2={ty} stroke="#8a8a8a" strokeWidth="1.5" strokeDasharray="6 6" vectorEffect="non-scaling-stroke" />
        <polyline clipPath={`url(#above-${id})`} points={pts} fill="none" stroke="var(--danger)" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        <polyline clipPath={`url(#below-${id})`} points={pts} fill="none" stroke="var(--ok)" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
        <span className="flex items-center gap-1.5">
          <span className="h-[3px] w-3.5 bg-danger" />
          Giá cao hơn mức báo
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-[3px] w-3.5 bg-ok" />
          Giá bằng hoặc thấp hơn mức báo
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3.5 border-t-2 border-dashed border-subtle" />
          Mức báo {formatVnd(threshold)}
        </span>
        <span className="flex-1" />
        <span>
          {formatDateTime(points[0].recorded_at)} → {formatDateTime(last.recorded_at)} ·{" "}
          <b className={lastAbove ? "text-danger" : "text-ok"}>{formatVnd(last.price)}</b>
        </span>
      </div>
    </div>
  );
}
