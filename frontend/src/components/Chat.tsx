"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import Composer, { SUGGESTIONS } from "@/components/Composer";
import Home from "@/components/Home";
import { ArrowLeftIcon, GridIcon, ListIcon, LogoMark } from "@/components/Icons";
import { ProductGrid, ProductTable, Thumb } from "@/components/ProductCard";
import ProductDrawer from "@/components/ProductDrawer";
import { formatVnd, type ProductCard as ProductCardT, type SearchQuery, type SizeAdvice } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useChat, type AssistantMsg } from "@/lib/chat";

const VIEW_KEY = "clickbuy.view";

/** `id`: mở cuộc trò chuyện đã lưu (/c/<id>); không có id = trang chủ / cuộc mới. */
/** `fresh`: trang /new — khung trò chuyện trống, con trỏ nằm sẵn trong ô hỏi. */
export default function Chat({ id, fresh = false }: { id?: string; fresh?: boolean }) {
  const { messages, conversationId, busy, loading, loadError, open, newChat, requestFocus } = useChat();
  const { ready } = useAuth();

  useEffect(() => {
    if (!ready) return; // chờ đọc xong token: cuộc trò chuyện của tài khoản cần token mới mở được
    if (id && id !== conversationId) open(id);
    else if (!id && conversationId && !busy) newChat(); // vào lại trang chủ / trang mới -> trống (cuộc cũ vẫn lưu)
    if (fresh) requestFocus();
    // chỉ chạy khi đổi địa chỉ; conversationId đổi do chính trang này gửi câu hỏi thì không mở lại
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, ready]);

  if (id && loadError && messages.length === 0) {
    return (
      <main className="flex flex-col items-center gap-3 px-8 py-24 text-center">
        <p className="text-[17px] font-semibold">Không mở được cuộc trò chuyện</p>
        <p className="max-w-md text-sm text-muted">{loadError} Cuộc trò chuyện có thể đã bị xoá, quá 30 ngày, hoặc thuộc tài khoản khác.</p>
        <Link href="/" className="btn btn-primary mt-2">
          Về trang chủ
        </Link>
      </main>
    );
  }
  if (id && (loading || (id !== conversationId && messages.length === 0))) {
    return (
      <p className="px-8 py-24 text-center text-sm text-muted" role="status">
        Đang tải cuộc trò chuyện…
      </p>
    );
  }
  return messages.length === 0 && !fresh ? <Home /> : <Conversation />;
}

function Conversation() {
  const router = useRouter();
  const { messages, conversationId, busy, newChat: reset, send, setDraft, requestFocus } = useChat();
  const goHome = () => {
    reset();
    router.push("/");
  };
  const newChat = () => {
    reset();
    router.push("/new");
    requestFocus();
  };
  const [view, setView] = useState<"table" | "grid">("table");
  const [drawer, setDrawer] = useState<{ msgId: number; ref: string } | null>(null);
  const [highlight, setHighlight] = useState<string | null>(null);
  // ảnh bảng size đã gửi theo mã SP (chỉ giữ trong phiên, ảnh không được lưu ở server)
  const [charts, setCharts] = useState<Record<string, string>>({});
  const [busyChart, setBusyChart] = useState<string | null>(null);
  useEffect(() => setCharts({}), [conversationId]);
  const bottom = useRef<HTMLDivElement>(null);
  const lastAnswer = useRef<HTMLLIElement>(null);

  useEffect(() => {
    try {
      const v = localStorage.getItem(VIEW_KEY);
      if (v === "grid" || v === "table") setView(v);
    } catch {
      /* bỏ qua */
    }
  }, []);
  function changeView(v: "table" | "grid") {
    setView(v);
    try {
      localStorage.setItem(VIEW_KEY, v);
    } catch {
      /* bỏ qua */
    }
  }

  // Gửi câu mới -> cuộn xuống cuối. Câu trả lời bắt đầu hiện -> cuộn tới ĐẦU câu trả lời (không cuộn theo từng chữ).
  const last = messages[messages.length - 1];
  const lastProducts = last?.role === "assistant" ? last.products.length : 0;
  const hasText = last?.role === "assistant" && last.text.length > 0;
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length]);
  useEffect(() => {
    if (lastProducts || hasText) lastAnswer.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [lastProducts, hasText]);

  const assistants = messages.filter((m): m is AssistantMsg => m.role === "assistant");
  const latestSize = [...assistants].reverse().find((m) => m.size)?.size ?? null;
  const latestQuery = [...assistants].reverse().find((m) => m.query)?.query ?? null;
  const questions = messages.filter((m) => m.role === "user").length;
  const title = messages.find((m) => m.role === "user" && m.text)?.text ?? "Tìm bằng ảnh";

  /** Mã P1… thuộc tin gần nhất (tính từ tin hiện tại trở lên) có sản phẩm đó, vd "so sánh P1 và P2". */
  const ownerOf = useCallback(
    (msgId: number, ref: string) =>
      [...assistants].reverse().find((m) => m.id <= msgId && m.products.some((p) => p.ref === ref)),
    [assistants],
  );

  const drawerMsg = drawer ? assistants.find((m) => m.id === drawer.msgId) : undefined;
  const closeDrawer = useCallback(() => setDrawer(null), []);
  const navDrawer = useCallback((ref: string) => setDrawer((d) => (d ? { ...d, ref } : d)), []);

  function openRef(msgId: number, ref: string) {
    const owner = ownerOf(msgId, ref);
    if (!owner) return;
    setDrawer({ msgId: owner.id, ref });
    setHighlight(`${owner.id}-${ref}`);
    setTimeout(() => setHighlight(null), 1600);
  }

  return (
    <main className="px-8 py-6">
      <div className="mx-auto flex max-w-[1120px] flex-col gap-4">
        <div className="flex items-center gap-2.5">
          <button onClick={goHome} disabled={busy} aria-label="Về trang chủ" className="btn btn-secondary w-8 px-0">
            <ArrowLeftIcon size={16} />
          </button>
          <h1 className="truncate text-[26px] font-semibold tracking-[-0.02em]">{questions ? title : "Cuộc trò chuyện mới"}</h1>
          {questions > 0 && <span className="tag shrink-0">{questions} câu hỏi</span>}
          <span className="flex-1" />
          {questions > 0 && (
            <button onClick={newChat} disabled={busy} className="btn btn-secondary">
              Cuộc trò chuyện mới
            </button>
          )}
        </div>

        <div className="grid grid-cols-[minmax(0,2fr)_minmax(280px,1fr)] items-start gap-4">
          <div className="flex min-w-0 flex-col gap-4">
            {messages.length === 0 && (
              <section className="card flex flex-col gap-3 px-5 py-5">
                <div className="flex items-center gap-2">
                  <LogoMark size={24} />
                  <span className="text-sm font-semibold">ClickBuy</span>
                </div>
                <p className="text-base leading-[1.7]">
                  Chào bạn, hôm nay bạn muốn tìm gì? Cứ mô tả món đồ, kiểu dáng, màu sắc và ngân sách, hoặc gửi một tấm ảnh nhé.
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {SUGGESTIONS.slice(0, 4).map((q) => (
                    <button key={q} onClick={() => send(q)} disabled={busy} className="inline-flex min-h-8 items-center rounded-full bg-soft px-3 text-[13px] font-medium hover:bg-line2">
                      {q}
                    </button>
                  ))}
                </div>
              </section>
            )}
            <ol className="flex flex-col gap-4">
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <li key={m.id} className="flex max-w-[75%] flex-col items-end gap-2 self-end">
                    {m.image && (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={m.image} alt="Ảnh bạn gửi" className="max-h-48 rounded-2xl border border-line object-cover" />
                    )}
                    {m.hadImage && (
                      <span className="thumb-empty flex h-20 w-28 items-center justify-center rounded-2xl px-2 text-center text-[11px] text-muted">
                        Đã gửi 1 ảnh (ảnh không được lưu)
                      </span>
                    )}
                    {m.text && <span className="rounded-[20px_20px_6px_20px] bg-soft px-[18px] py-3 text-sm leading-normal">{m.text}</span>}
                  </li>
                ) : (
                  <li key={m.id} ref={i === messages.length - 1 ? lastAnswer : undefined} className="flex scroll-mt-20 flex-col gap-4">
                    {m.status && (
                      <p className="flex items-center gap-2 text-[13px] text-muted" role="status">
                        <span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> {m.status}
                      </p>
                    )}
                    {m.error && <p className="rounded-xl bg-[#fdecea] px-3 py-2 text-[13px] text-danger">{m.error}</p>}
                    {m.text && (
                      <section aria-label="Câu trả lời" className="card flex flex-col gap-2.5 px-5 py-4">
                        <div className="flex items-center gap-2">
                          <LogoMark size={24} />
                          <span className="text-sm font-semibold">ClickBuy</span>
                        </div>
                        <AnswerText text={m.text} typing={!m.done} onRef={(ref) => openRef(m.id, ref)} />
                      </section>
                    )}
                    {m.products.length > 0 && (
                      <section aria-label="Sản phẩm gợi ý" className="card overflow-hidden">
                        <div className="flex items-center gap-2.5 px-4 py-3">
                          <h2 className="text-sm font-semibold">Sản phẩm gợi ý</h2>
                          <span className="tag">{m.products.length}</span>
                          <span className="flex-1" />
                          <div role="group" aria-label="Kiểu hiển thị" className="flex rounded-full bg-soft p-[3px]">
                            <Seg on={view === "table"} onClick={() => changeView("table")} icon={<ListIcon size={14} />}>
                              Bảng
                            </Seg>
                            <Seg on={view === "grid"} onClick={() => changeView("grid")} icon={<GridIcon size={14} />}>
                              Lưới
                            </Seg>
                          </div>
                        </div>
                        {view === "table" ? (
                          <ProductTable products={m.products} scope={m.id} highlight={highlight} onOpen={(ref) => setDrawer({ msgId: m.id, ref })} />
                        ) : (
                          <ProductGrid products={m.products} scope={m.id} highlight={highlight} onOpen={(ref) => setDrawer({ msgId: m.id, ref })} />
                        )}
                        <p className="bg-soft2 px-4 py-2.5 text-xs text-muted">Giá và lượt bán lấy trực tiếp từ TikTok Shop. Đánh giá sản phẩm xem tại link.</p>
                      </section>
                    )}
                  </li>
                ),
              )}
            </ol>
            <div ref={bottom} />
            <div className="sticky bottom-4 z-10">
              <Composer variant="chat" />
            </div>
          </div>

          <aside className="sticky top-[72px] flex flex-col gap-4">
            {latestSize && (
              <SizeCard
                a={latestSize}
                product={latestSize.ref ? ownerOf(Number.MAX_SAFE_INTEGER, latestSize.ref)?.products.find((p) => p.ref === latestSize.ref) : undefined}
                onRef={(ref) => openRef(Number.MAX_SAFE_INTEGER, ref)}
              />
            )}
            {latestQuery && <QueryCard q={latestQuery} />}
            <WatchSummary />
          </aside>
        </div>
      </div>

      {drawer && drawerMsg && (
        <ProductDrawer
          products={drawerMsg.products}
          current={drawer.ref}
          onNavigate={navDrawer}
          onClose={closeDrawer}
          onAsk={(t) => {
            setDrawer(null);
            send(t);
          }}
          onDraft={(t) => {
            setDrawer(null);
            setDraft(t);
            requestFocus();
          }}
          size={[...assistants].reverse().find((m) => m.size?.ref === drawer.ref)?.size ?? null}
          chart={charts[drawer.ref] ?? null}
          busyChart={busyChart === drawer.ref}
          onChart={async (image) => {
            const ref = drawer.ref;
            setCharts((s) => ({ ...s, [ref]: image }));
            setBusyChart(ref);
            await send(`Đây là bảng size của ${ref}, mình nên mặc size nào?`, image);
            setBusyChart(null);
          }}
        />
      )}
    </main>
  );
}

function Seg({ on, onClick, icon, children }: { on: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={on}
      className={`inline-flex min-h-7 items-center gap-1.5 rounded-full px-3 text-xs font-semibold ${on ? "bg-white text-ink shadow-[0_1px_2px_rgba(0,0,0,0.12)]" : "text-muted"}`}
    >
      {icon}
      {children}
    </button>
  );
}

/** Câu trả lời; mã [P1], P2... in đậm, bấm vào để mở chi tiết sản phẩm. */
function AnswerText({ text, typing, onRef }: { text: string; typing?: boolean; onRef: (ref: string) => void }) {
  // bỏ ký hiệu in đậm markdown (**...**) để không lộ dấu *; dòng bắt đầu bằng "- " / "• " / "* " -> gạch đầu dòng
  const lines = text.replace(/\*\*/g, "").split("\n");
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const raw of lines) {
    const bullet = raw.match(/^\s*(?:[-•*]|\d+[.)])\s+(.*)$/);
    const line = bullet ? bullet[1] : raw;
    if (!bullet && !line.trim()) continue;
    const last = blocks[blocks.length - 1];
    if (last && last.list === !!bullet) last.lines.push(line);
    else blocks.push({ list: !!bullet, lines: [line] });
  }
  const cursor = typing && <span aria-hidden className="ml-[3px] inline-block h-[17px] w-2 translate-y-[3px] animate-pulse rounded-sm bg-primary" />;
  return (
    <div className="flex flex-col gap-2 text-base leading-[1.7]">
      {blocks.map((b, bi) => {
        const isLast = bi === blocks.length - 1;
        return b.list ? (
          <ul key={bi} className="flex flex-col gap-1.5">
            {b.lines.map((l, li) => (
              <li key={li} className="relative pl-5 before:absolute before:left-1.5 before:top-[0.72em] before:h-1.5 before:w-1.5 before:rounded-full before:bg-ink">
                <WithRefs text={l} onRef={onRef} />
                {isLast && li === b.lines.length - 1 && cursor}
              </li>
            ))}
          </ul>
        ) : (
          <p key={bi}>
            {b.lines.map((l, li) => (
              <span key={li}>
                {li > 0 && <br />}
                <WithRefs text={l} onRef={onRef} />
              </span>
            ))}
            {isLast && cursor}
          </p>
        );
      })}
      {blocks.length === 0 && cursor}
    </div>
  );
}

/** Mã [P1], P2... in đậm, bấm vào để mở chi tiết sản phẩm. */
function WithRefs({ text, onRef }: { text: string; onRef: (ref: string) => void }) {
  // model đôi khi viết "[P1]", đôi khi "P1"
  const parts = text.split(/(\[P\d+\]|\bP\d+\b)/g);
  return (
    <>
      {parts.map((part, i) => {
        const m = part.match(/^\[?(P\d+)\]?$/);
        if (!m) return <span key={i}>{part}</span>;
        return (
          <button key={i} onClick={() => onRef(m[1])} className="font-bold hover:underline" title={`Xem chi tiết ${m[1]}`}>
            {m[1]}
          </button>
        );
      })}
    </>
  );
}

const ORDER = ["XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL"];

function SizeCard({ a, product, onRef }: { a: SizeAdvice; product?: ProductCardT; onRef: (ref: string) => void }) {
  const rec = a.recommended_size;
  const alt = a.alternative_size;
  const altBigger = rec && alt && ORDER.includes(rec) && ORDER.includes(alt) ? ORDER.indexOf(alt) > ORDER.indexOf(rec) : null;
  const fromShop = !!a.size_table?.length;
  const ref = a.ref;
  return (
    <section aria-label="Tư vấn size" className="card flex flex-col gap-3 p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Tư vấn size</h2>
        {ref && (
          <button onClick={() => onRef(ref)} className="ref-badge h-[22px] min-w-7 text-xs" title={`Xem chi tiết ${ref}`}>
            {ref}
          </button>
        )}
      </div>
      <button
        onClick={() => ref && onRef(ref)}
        disabled={!ref}
        className="flex items-center gap-3.5 rounded-2xl bg-soft2 p-3 text-left enabled:hover:bg-soft"
        title={ref ? `Xem chi tiết ${ref}` : undefined}
      >
        {(product || a.name) && <Thumb p={product ?? { image_url: null, name: a.name ?? "" }} className="h-[72px] w-[72px] shrink-0 rounded-xl" />}
        <span className="flex min-w-0 flex-col gap-1">
          {a.name && <span className="line-clamp-2 text-xs leading-snug text-muted">{a.name}</span>}
          {rec ? (
            <span className="flex flex-wrap items-center gap-2">
              <span className="text-[13px] text-muted">Nên chọn</span>
              <span className="inline-flex h-7 min-w-7 items-center justify-center rounded-lg bg-primary px-2 text-[15px] font-bold text-white">{rec}</span>
            </span>
          ) : (
            <span className="text-[13px] font-medium leading-snug">{a.needs_gender ? "Cần biết bạn mặc đồ nam hay nữ" : "Chưa đủ thông tin để gợi ý size"}</span>
          )}
          {rec && alt && (
            <span className="text-xs text-muted">
              {altBigger === false ? "Thích ôm gọn hơn" : "Thích rộng, dài hơn"}: size {alt}
            </span>
          )}
        </span>
      </button>
      {!rec && !fromShop && (
        <p className="text-[13px] leading-relaxed">
          {a.needs_gender ? "Bảng size nam và nữ khác nhau, bạn trả lời ClickBuy để có gợi ý chính xác." : "Tên sản phẩm chưa đủ thông tin. Gửi ảnh bảng size của shop để ClickBuy đọc giúp."}
        </p>
      )}
      {fromShop && (
        <div>
          <h3 className="mb-1 text-[13px] font-semibold">Các size mặc thế nào</h3>
          <table className="w-full text-[13px]">
            <tbody>
              {a.size_table!.map((r) => (
                <tr key={r.size} className={`border-t border-soft ${r.verdict === "Đề xuất" ? "font-semibold" : ""}`}>
                  <td className="w-12 py-2 align-top">{r.size}</td>
                  <td className="py-2 align-top text-muted">
                    {Object.entries(r.parts)
                      .map(([k, v]) => `${k} ${v}`)
                      .join(" · ")}
                  </td>
                  <td className={`py-2 pl-2 text-right align-top text-xs ${r.verdict === "Đề xuất" ? "text-primary" : r.verdict === "Không nên" ? "text-muted" : ""}`}>
                    {r.verdict}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div>
        {(a.height_cm || a.weight_kg) && (
          <Kv k="Chiều cao · cân nặng" v={[a.height_cm && `${a.height_cm} cm`, a.weight_kg && `${a.weight_kg} kg`].filter(Boolean).join(" · ")} />
        )}
        {a.chart_size_by_height && <Kv k="Theo chiều cao" v={a.chart_size_by_height} />}
        {a.chart_size_by_weight && <Kv k="Theo cân nặng" v={a.chart_size_by_weight} />}
        {!fromShop && <Kv k="Form (từ tên sản phẩm)" v={a.fit === "rộng" ? "Rộng, boxy" : a.fit === "ôm" ? "Ôm" : "Không ghi"} />}
        {a.fit_pref && <Kv k="Bạn thích mặc" v={a.fit_pref[0].toUpperCase() + a.fit_pref.slice(1)} />}
      </div>
    </section>
  );
}

function Kv({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex justify-between gap-3 border-t border-soft py-2 text-[13px]">
      <span className="text-muted">{k}</span>
      <span className="font-medium">{v}</span>
    </div>
  );
}

const SORT_LABEL: Record<string, string> = { units_sold: "Bán chạy nhất", price: "Giá thấp trước", price_desc: "Giá cao trước" };

function QueryCard({ q }: { q: SearchQuery }) {
  const tags: string[] = [];
  if (q.product_type) tags.push(q.product_type[0].toUpperCase() + q.product_type.slice(1));
  if (q.gender) tags.push(q.gender === "unisex" ? "Unisex" : q.gender === "nam" ? "Nam" : "Nữ");
  if (q.brand_text) tags.push(q.brand_text);
  for (const a of q.attributes ?? []) tags.push(a);
  if (q.price_min && q.price_max) tags.push(`${formatVnd(q.price_min)} – ${formatVnd(q.price_max)}`);
  else if (q.price_max) tags.push(`Dưới ${formatVnd(q.price_max)}`);
  else if (q.price_min) tags.push(`Từ ${formatVnd(q.price_min)}`);
  if (q.sort && SORT_LABEL[q.sort]) tags.push(SORT_LABEL[q.sort]);
  tags.push("TikTok Shop");
  return (
    <section aria-label="Bạn đang tìm" className="card flex flex-col gap-2.5 p-4">
      <h2 className="text-sm font-semibold">Bạn đang tìm</h2>
      <div className="flex flex-wrap gap-1.5">
        {tags.map((t) => (
          <span key={t} className="tag">
            {t}
          </span>
        ))}
      </div>
      <p className="text-xs text-muted">Muốn đổi điều kiện, cứ nhắn thêm ở ô Hỏi ClickBuy.</p>
    </section>
  );
}

function WatchSummary() {
  const { email, items, requireLogin } = useAuth();
  const n = items?.length ?? 0;
  return (
    <section aria-label="Theo dõi giá" className="card flex flex-col gap-2.5 p-4">
      <h2 className="text-sm font-semibold">Theo dõi giá</h2>
      <p className="text-[13px] leading-relaxed">
        {!email
          ? "Đăng nhập để lưu sản phẩm và nhận email khi giá giảm."
          : n
            ? `Bạn đang theo dõi ${n} sản phẩm. ClickBuy sẽ gửi email khi giá giảm tới mức bạn đặt.`
            : "Bấm Theo dõi ở sản phẩm bất kỳ để nhận email khi giá giảm."}
      </p>
      {email ? (
        <Link href="/watchlist" className="btn btn-secondary self-start">
          Mở danh sách theo dõi
        </Link>
      ) : (
        <button onClick={() => requireLogin()} className="btn btn-primary self-start">
          Đăng nhập
        </button>
      )}
    </section>
  );
}
