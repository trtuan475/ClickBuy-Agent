"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Composer, { SUGGESTIONS } from "@/components/Composer";
import Home from "@/components/Home";
import { GridIcon, ListIcon, LogoMark } from "@/components/Icons";
import { ProductGrid, ProductTable, Thumb } from "@/components/ProductCard";
import ProductDrawer from "@/components/ProductDrawer";
import { formatVnd, type SearchQuery, type SizeAdvice } from "@/lib/api";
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
  const { messages, conversationId, busy, send, setDraft, requestFocus } = useChat();
  const [view, setView] = useState<"table" | "grid">("grid");
  const [drawer, setDrawer] = useState<{ msgId: number; ref: string } | null>(null);
  const [highlight, setHighlight] = useState<string | null>(null);
  const [cardToFocus, setCardToFocus] = useState<string | null>(null);
  const results = useRef<HTMLDivElement>(null);
  const thread = useRef<HTMLDivElement>(null);

  // ảnh bảng size đã gửi theo mã SP (chỉ giữ trong phiên, ảnh không được lưu ở server)
  const [charts, setCharts] = useState<Record<string, string>>({});
  const [busyChart, setBusyChart] = useState<string | null>(null);
  useEffect(() => {
    setCharts({});
    setDrawer(null);
    setHighlight(null);
  }, [conversationId]);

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

  const assistants = messages.filter((m): m is AssistantMsg => m.role === "assistant");
  const found = assistants.filter((m) => m.products.length > 0);
  const latestResultId = found[found.length - 1]?.id;
  const lastMessage = messages[messages.length - 1];
  const hasAnswer = lastMessage?.role === "assistant" && Boolean(lastMessage.text);
  const latestSize = [...assistants].reverse().find((m) => m.size)?.size ?? null;
  const title = messages.find((m) => m.role === "user" && m.text)?.text || "Tìm bằng ảnh";

  useEffect(() => {
    const el = thread.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages.length, hasAnswer]);

  useEffect(() => {
    if (latestResultId == null || !results.current) return;
    const group = results.current.querySelector<HTMLElement>(`#results-${latestResultId}`);
    if (group) results.current.scrollTop = group.offsetTop;
  }, [latestResultId]);

  useEffect(() => {
    if (!cardToFocus || drawer) return;
    const card = document.getElementById(`card-${cardToFocus}`);
    card?.scrollIntoView({ block: "nearest" });
    card?.querySelector("button")?.focus({ preventScroll: true });
    setCardToFocus(null);
  }, [cardToFocus, drawer]);

  /** Mã P1… thuộc tin gần nhất (tính từ tin hiện tại trở lên) có sản phẩm đó, vd "so sánh P1 và P2". */
  const ownerOf = useCallback(
    (msgId: number, ref: string) =>
      [...assistants].reverse().find((m) => m.id <= msgId && m.products.some((p) => p.ref === ref)),
    [assistants],
  );

  const drawerMsg = drawer ? assistants.find((m) => m.id === drawer.msgId) : undefined;
  const closeDrawer = useCallback(() => {
    if (drawer) setCardToFocus(`${drawer.msgId}-${drawer.ref}`);
    setDrawer(null);
  }, [drawer]);
  const navDrawer = useCallback((ref: string) => setDrawer((d) => (d ? { ...d, ref } : d)), []);

  function focusRef(msgId: number, ref: string) {
    const owner = ownerOf(msgId, ref);
    if (!owner) return;
    setDrawer(null);
    setHighlight(null);
    setCardToFocus(`${owner.id}-${ref}`);
  }

  const sizeOwner = latestSize?.ref ? ownerOf(Number.MAX_SAFE_INTEGER, latestSize.ref) : undefined;
  const sizeProduct = sizeOwner?.products.find((p) => p.ref === latestSize?.ref);

  return (
    <main className="grid h-[calc(100dvh-64px)] grid-cols-[clamp(260px,30.55vw,440px)_minmax(0,1fr)] overflow-hidden">
      <section aria-label="Cuộc trò chuyện" className="flex min-h-0 min-w-0 flex-col border-r-2 border-ink">
        <div ref={thread} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pb-4 pt-6">
          {messages.length === 0 && (
            <section className="card flex flex-col gap-3 p-4">
              <h1 className="font-display text-2xl font-extrabold">Cuộc trò chuyện mới</h1>
              <p className="text-sm leading-relaxed">Mô tả món đồ, kiểu dáng, màu sắc và ngân sách, hoặc gửi một tấm ảnh nhé.</p>
              <div className="flex flex-wrap gap-2">
                {SUGGESTIONS.slice(0, 4).map((q) => (
                  <button key={q} onClick={() => send(q)} disabled={busy} className="btn btn-secondary whitespace-normal text-left">
                    {q}
                  </button>
                ))}
              </div>
            </section>
          )}
          <ol className="flex flex-col gap-3.5">
            {messages.map((m) =>
              m.role === "user" ? (
                <li key={m.id} className="flex max-w-[85%] flex-col items-end gap-2 self-end">
                  {m.image && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={m.image} alt="Ảnh bạn gửi" className="max-h-48 rounded-2xl border-2 border-ink object-cover" />
                  )}
                  {m.hadImage && (
                    <span className="thumb-empty flex h-20 w-28 items-center justify-center rounded-2xl px-2 text-center text-[11px] text-muted">
                      Đã gửi 1 ảnh (ảnh không được lưu)
                    </span>
                  )}
                  {m.text && <span className="break-words rounded-[18px_18px_4px_18px] bg-ink px-4 py-2.5 text-sm leading-relaxed text-white">{m.text}</span>}
                </li>
              ) : (
                <li key={m.id} className="flex flex-col gap-3">
                  {m.status && (
                    <p className="flex items-center gap-2 text-[13px] text-muted" role="status">
                      <span className="h-2 w-2 animate-pulse rounded-full bg-primary" /> {m.status}
                    </p>
                  )}
                  {m.error && <p className="rounded-xl bg-pink px-3 py-2 text-[13px] text-danger" role="alert">{m.error}</p>}
                  {m.text && (
                    <section aria-label="Câu trả lời" className="card flex flex-col gap-2 px-4 py-3.5">
                      <div className="flex items-center gap-2">
                        <LogoMark size={24} />
                        <span className="font-display text-base font-extrabold">ClickBuy</span>
                      </div>
                      <AnswerText
                        text={m.text}
                        typing={!m.done}
                        onRef={(ref) => focusRef(m.id, ref)}
                        onPreview={(ref) => {
                          const owner = ref ? ownerOf(m.id, ref) : undefined;
                          setHighlight(owner ? `${owner.id}-${ref}` : null);
                        }}
                      />
                    </section>
                  )}
                </li>
              ),
            )}
          </ol>
          {latestSize && (
            <div className="mt-3.5">
              {sizeOwner && sizeProduct ? (
                <button
                  onClick={() => setDrawer({ msgId: sizeOwner.id, ref: sizeProduct.ref })}
                  className="card lift-card flex w-full items-center gap-3 !bg-yellow p-3 text-left"
                >
                  <Thumb p={sizeProduct} className="h-14 w-14 shrink-0 -rotate-3 rounded-lg border-2 border-ink" />
                  <span className="min-w-0 flex-1">
                    <span className="block font-display text-lg font-extrabold">
                      {latestSize.recommended_size ? `Size ${latestSize.recommended_size} · ${sizeProduct.ref}` : `Tư vấn size · ${sizeProduct.ref}`}
                    </span>
                    <span className="line-clamp-1 text-xs">{sizeProduct.name}</span>
                  </span>
                  <span className="shrink-0 text-xs font-bold">Xem từng cỡ ↗</span>
                </button>
              ) : (
                <SizeCard a={latestSize} />
              )}
            </div>
          )}
        </div>
        <div className="border-t-2 border-ink px-4 pb-4 pt-3">
          <Composer variant="chat" />
        </div>
      </section>

      <div ref={results} className={`relative min-w-0 overflow-y-auto overscroll-contain ${drawer && drawerMsg ? "hidden" : ""}`}>
        {found.length === 0 && messages.length > 0 && (
          <section className="px-7 py-6">
            <h1 className="break-words font-display text-[40px] font-black leading-[1.15] tracking-tight">{title}</h1>
            <p className="mt-3 text-sm text-muted">{busy ? "Sản phẩm sẽ xuất hiện ở đây khi ClickBuy tìm được mẫu phù hợp." : "Chưa có sản phẩm gợi ý."}</p>
          </section>
        )}
        {found.map((m) => {
          const question = messages[messages.findIndex((item) => item.id === m.id) - 1];
          const heading = question?.role === "user" && question.text ? question.text : "Sản phẩm gợi ý";
          return (
            <section key={m.id} id={`results-${m.id}`} aria-labelledby={`results-title-${m.id}`} className="px-4 pb-10 pt-5 min-[1280px]:px-7">
              <div className="mb-3 flex flex-wrap items-center gap-2.5">
                <h1 id={`results-title-${m.id}`} className="min-w-0 break-words font-display text-[clamp(28px,2.8vw,40px)] font-black leading-[1.15] tracking-tight">
                  {heading}
                </h1>
                <span className="tag shrink-0 !bg-yellow">{m.products.length} mẫu</span>
              </div>
              <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
                <QueryTags query={m.query} />
                <div role="group" aria-label="Kiểu hiển thị" className="ml-auto flex gap-1 rounded-full border-2 border-ink bg-white p-0.5">
                  <Seg on={view === "table"} onClick={() => changeView("table")} icon={<ListIcon size={14} />}>Bảng</Seg>
                  <Seg on={view === "grid"} onClick={() => changeView("grid")} icon={<GridIcon size={14} />}>Lưới</Seg>
                </div>
              </div>
              {view === "table" ? (
                <ProductTable products={m.products} scope={m.id} highlight={highlight} onOpen={(ref) => setDrawer({ msgId: m.id, ref })} />
              ) : (
                <ProductGrid products={m.products} scope={m.id} highlight={highlight} onOpen={(ref) => setDrawer({ msgId: m.id, ref })} />
              )}
            </section>
          );
        })}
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
          busy={busy}
          onChart={async (image) => {
            const ref = drawer.ref;
            setCharts((s) => ({ ...s, [ref]: image }));
            setBusyChart(ref);
            try {
              await send(`Đây là bảng size của ${ref}, mình nên mặc size nào?`, image);
            } finally {
              setBusyChart(null);
            }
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
      className={`inline-flex min-h-7 items-center gap-1.5 rounded-full px-3 text-xs font-semibold ${on ? "bg-ink text-white" : "text-muted"}`}
    >
      {icon}
      {children}
    </button>
  );
}

/** Câu trả lời; mã [P1], P2... in đậm, bấm vào để mở chi tiết sản phẩm. */
function AnswerText({ text, typing, onRef, onPreview }: {
  text: string;
  typing?: boolean;
  onRef: (ref: string) => void;
  onPreview: (ref: string | null) => void;
}) {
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
    <div className="flex flex-col gap-2 break-words text-[15px] leading-relaxed">
      {blocks.map((b, bi) => {
        const isLast = bi === blocks.length - 1;
        return b.list ? (
          <ul key={bi} className="flex flex-col gap-1.5">
            {b.lines.map((l, li) => (
              <li key={li} className="relative pl-5 before:absolute before:left-1.5 before:top-[0.72em] before:h-1.5 before:w-1.5 before:rounded-full before:bg-ink">
                <WithRefs text={l} onRef={onRef} onPreview={onPreview} />
                {isLast && li === b.lines.length - 1 && cursor}
              </li>
            ))}
          </ul>
        ) : (
          <p key={bi}>
            {b.lines.map((l, li) => (
              <span key={li}>
                {li > 0 && <br />}
                <WithRefs text={l} onRef={onRef} onPreview={onPreview} />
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
function WithRefs({ text, onRef, onPreview }: {
  text: string;
  onRef: (ref: string) => void;
  onPreview: (ref: string | null) => void;
}) {
  // model đôi khi viết "[P1]", đôi khi "P1"
  const parts = text.split(/(\[P\d+\]|\bP\d+\b)/g);
  return (
    <>
      {parts.map((part, i) => {
        const m = part.match(/^\[?(P\d+)\]?$/);
        if (!m) return <span key={i}>{part}</span>;
        return (
          <button
            key={i}
            onClick={() => onRef(m[1])}
            onMouseEnter={() => onPreview(m[1])}
            onMouseLeave={() => onPreview(null)}
            onFocus={() => onPreview(m[1])}
            onBlur={() => onPreview(null)}
            className="answer-ref"
            title={`Tới sản phẩm ${m[1]}`}
          >
            {m[1]}
          </button>
        );
      })}
    </>
  );
}


function SizeCard({ a }: { a: SizeAdvice }) {
  const rec = a.recommended_size;
  const alt = a.alternative_size;
  const fromShop = Boolean(a.size_table?.length);
  return (
    <section aria-label="Tư vấn size" className="card flex flex-col gap-3 p-4">
      <h2 className="font-display text-lg font-extrabold">Tư vấn size</h2>
      {a.source && <p className="text-xs text-muted">{a.source}</p>}
      <div className="flex min-w-0 flex-col gap-1 rounded-xl bg-soft2 p-3">
        {a.name && <span className="text-xs text-muted">{a.name}</span>}
        {rec ? (
          <span className="flex flex-wrap items-center gap-2 text-sm">
            Nên chọn <strong className="tag !bg-yellow">{rec}</strong>
          </span>
        ) : (
          <span className="text-sm">{a.needs_gender ? "Cần biết bạn mặc đồ nam hay nữ" : "Chưa đủ thông tin để gợi ý size"}</span>
        )}
        {rec && alt && <span className="text-xs text-muted">Có thể cân nhắc size {alt}</span>}
      </div>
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

function QueryTags({ query: q }: { query: SearchQuery | null }) {
  const tags: string[] = [];
  if (q?.product_type) tags.push(q.product_type[0].toUpperCase() + q.product_type.slice(1));
  if (q?.gender) tags.push(q.gender === "unisex" ? "Unisex" : q.gender === "nam" ? "Nam" : "Nữ");
  if (q?.brand_text) tags.push(q.brand_text);
  for (const attribute of q?.attributes ?? []) tags.push(attribute);
  if (q?.price_min && q.price_max) tags.push(`${formatVnd(q.price_min)} – ${formatVnd(q.price_max)}`);
  else if (q?.price_max) tags.push(`Dưới ${formatVnd(q.price_max)}`);
  else if (q?.price_min) tags.push(`Từ ${formatVnd(q.price_min)}`);
  if (q?.sort && SORT_LABEL[q.sort]) tags.push(SORT_LABEL[q.sort]);
  tags.push("TikTok Shop");

  return (
    <div aria-label="Điều kiện tìm kiếm" className="flex flex-wrap gap-1.5">
      {[...new Set(tags)].map((tag) => <span key={tag} className="tag">{tag}</span>)}
    </div>
  );
}
