"use client";

// Tư vấn size ngay trong khung chi tiết sản phẩm: gửi ảnh bảng size của shop, xem từng cỡ mặc thế nào theo từng phần
// cơ thể (hình người + bảng). Ảnh đã gửi được giữ lại ở đây (theo mã sản phẩm) để đối chiếu.

import { useEffect, useRef, useState } from "react";
import { CameraIcon } from "@/components/Icons";
import { resizeImage, type SizeAdvice } from "@/lib/api";
import { useProfile } from "@/lib/profile";

// mức độ "lệch" để chọn câu tóm tắt cho 1 cỡ (nặng nhất trước)
const SEVERITY = ["rất rộng", "chật", "rộng", "dài", "ngắn", "hơi chật", "hơi rộng", "hơi dài", "hơi ngắn", "ôm"];
const LOOSE = new Set(["hơi rộng", "rộng", "rất rộng", "hơi dài", "dài"]);
const TIGHT = new Set(["hơi chật", "chật", "hơi ngắn", "ngắn"]);

/** Rộng/dài: xanh dương · Chật/ngắn: đỏ · Vừa (và ôm vừa người): xanh lá. */
export function fitColor(status: string): string {
  if (LOOSE.has(status)) return "var(--loose)";
  if (TIGHT.has(status)) return "var(--danger)";
  return "var(--ok)";
}

function headline(parts: Record<string, string>): string {
  const vals = Object.values(parts);
  if (!vals.length) return "";
  const worst = SEVERITY.find((s) => vals.includes(s));
  if (!worst) return "Cỡ này vừa với bạn";
  return worst === "ôm" ? "Cỡ này ôm người" : `Cỡ này ${worst}`;
}

function cap(s: string) {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

export default function SizeAssist({
  refCode,
  size,
  chart,
  busy,
  disabled,
  onSend,
}: {
  refCode: string;
  size: SizeAdvice | null;
  chart: string | null;
  busy: boolean;
  disabled: boolean;
  onSend: (image: string) => void;
}) {
  const { profile, openEditor } = useProfile();
  const table = size?.size_table ?? [];
  const [picked, setPicked] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [big, setBig] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  // kết quả mới -> chọn sẵn cỡ đề xuất
  useEffect(() => setPicked(size?.recommended_size ?? size?.size_table?.[0]?.size ?? null), [size]);

  async function pick(f: File | undefined) {
    setError(null);
    if (!f || busy || disabled || preparing) return;
    setPreparing(true);
    try {
      onSend(await resizeImage(f));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không đọc được ảnh");
    } finally {
      setPreparing(false);
      if (file.current) file.current.value = "";
    }
  }

  const who = [profile?.gender && cap(profile.gender), profile?.height_cm && `${profile.height_cm} cm`, profile?.weight_kg && `${profile.weight_kg} kg`].filter(Boolean);
  const row = table.find((r) => r.size === picked);
  const basis = [size?.height_cm && `${size.height_cm} cm`, size?.weight_kg && `${size.weight_kg} kg`].filter(Boolean).join(" · ");
  // số đo đã đổi sau khi tính -> nhắc tính lại
  const stale =
    size?.measurements_source === "saved" &&
    !!table.length &&
    ((profile?.height_cm ?? null) !== size.height_cm || (profile?.weight_kg ?? null) !== size.weight_kg || (profile?.fit_pref ?? null) !== (size.fit_pref ?? null));

  return (
    <section aria-label="Tư vấn size" className="card flex flex-col">
      <div className="flex items-center gap-3 rounded-t-[14px] border-b-2 border-ink bg-yellow px-4 py-3">
        <div className="flex-1 text-[13px] leading-relaxed">
          <h2 className="font-display text-xl font-extrabold">Tư vấn size</h2>
          {who.length ? <div>{who.join(" · ")}</div> : <div>Chưa lưu số đo</div>}
          <div>Sở thích về độ vừa vặn: {profile?.fit_pref ? { ôm: "Ôm sát", vừa: "Tiêu chuẩn", rộng: "Rộng" }[profile.fit_pref] : "Chưa chọn"}</div>
        </div>
        <button onClick={openEditor} className="btn btn-secondary min-h-9 rounded-full px-4 text-[13px] font-semibold">
          {who.length ? "Thay đổi" : "Nhập số đo"}
        </button>
      </div>

      {table.length > 0 ? (
        <div className="flex flex-col">
          {(size?.source || basis) && (
            <p className="px-4 pt-3 text-xs text-muted">{[size?.source, basis].filter(Boolean).join(" · ")}</p>
          )}
          <p className="px-4 pb-3 pt-2 font-display text-[28px] font-black leading-tight">{row ? headline(row.parts) : "Chọn một cỡ"}</p>
          <div className="px-4">
            <div role="group" aria-label="Các cỡ" className="flex flex-wrap gap-2">
              {table.map((r) => (
                <button
                  key={r.size}
                  aria-pressed={r.size === picked}
                  aria-label={`Cỡ ${r.size}${r.size === size?.recommended_size ? ", đề xuất" : ""}`}
                  onClick={() => setPicked(r.size)}
                  className={`btn relative min-w-14 flex-1 !rounded-xl py-1 font-display !text-base ${r.size === picked ? "btn-ink" : ""}`}
                >
                  {r.size}
                  {r.size === size?.recommended_size && <span aria-hidden className="absolute -right-1 -top-2 rotate-3 rounded-full border border-ink bg-primary px-1.5 text-[10px] leading-normal text-white">Đề xuất</span>}
                </button>
              ))}
            </div>
          </div>
          {row && (
            <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)] items-center gap-2 px-4 pt-2">
              <BodyFigure parts={row.parts} />
              <div className="grid gap-2">
                {Object.entries(row.parts).map(([k, v]) => (
                  <div key={k} className="flex flex-wrap items-center justify-between gap-1.5 rounded-lg border border-ink bg-bg px-2.5 py-2 text-[13px]">
                    <span>{k}</span>
                    <span className="rounded-full px-2 py-0.5 font-semibold text-white" style={{ background: fitColor(v) }}>
                      {cap(v)}
                    </span>
                  </div>
                ))}
                {row.verdict && row.verdict !== "Đề xuất" && <p className="text-xs text-muted">{row.verdict}</p>}
              </div>
            </div>
          )}
          {stale && <p className="mx-4 mb-3 rounded-xl bg-soft2 px-3 py-2 text-xs text-muted">Số đo đã thay đổi, gửi lại ảnh bảng size hoặc hỏi lại size {refCode} để tính lại.</p>}
        </div>
      ) : size?.recommended_size ? (
        <p className="px-4 pt-4 text-[13px] leading-relaxed">
          Theo bảng size chung: nên chọn <b>{size.recommended_size}</b>
          {size.alternative_size && `, thích rộng/ôm hơn có thể chọn ${size.alternative_size}`}. Gửi ảnh bảng size của shop để xem từng cỡ mặc thế nào.
        </p>
      ) : (
        <p className="px-4 pt-4 text-[13px] leading-relaxed text-muted">
          Chụp màn hình bảng size trên trang sản phẩm TikTok Shop rồi gửi, ClickBuy sẽ đọc và cho biết từng cỡ mặc vừa, rộng hay chật với bạn.
        </p>
      )}

      <div className="flex flex-col gap-2 p-4">
        <div className="flex items-center gap-3 rounded-xl border-2 border-dashed border-ink p-3">
          {chart ? (
            <button onClick={() => setBig((b) => !b)} title={big ? "Thu nhỏ ảnh" : "Xem ảnh bảng size đã gửi"} className="shrink-0">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={chart} alt="Ảnh bảng size đã gửi" className="h-14 w-14 rounded-lg object-cover shadow-[inset_0_0_0_1px_var(--line2)]" />
            </button>
          ) : (
            <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-lg bg-soft text-muted">
              <CameraIcon />
            </span>
          )}
          <div className="flex-1 text-[13px]">
            <div className="font-medium">Ảnh bảng size</div>
            <div className="text-xs text-muted">{busy ? "Đang đọc bảng size…" : preparing ? "Đang chuẩn bị ảnh…" : chart ? "Đã gửi, bấm ảnh để xem lại" : "Chưa gửi"}</div>
          </div>
          <button onClick={() => file.current?.click()} disabled={disabled || busy || preparing} className="btn btn-secondary min-h-9 rounded-full px-3.5 text-[13px]">
            {chart ? "Gửi ảnh khác" : "Gửi ảnh bảng size"}
          </button>
        </div>
        {chart && big && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={chart} alt="Ảnh bảng size đã gửi (phóng to)" onClick={() => setBig(false)} className="w-full cursor-zoom-out rounded-xl shadow-[inset_0_0_0_1px_var(--line2)]" />
        )}
        {error && <p className="text-xs text-danger">{error}</p>}
        <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
      </div>
    </section>
  );
}

// ---- Hình người: đường đo từng phần, tô màu theo mức vừa; nhãn bên trái nối tới đúng vị trí ----

// toạ độ trong viewBox 0 0 400 360; hình người đứng giữa x = 270
const MARKS: Record<string, { anchor: [number, number]; path: string }> = {
  "Chiều cao": { anchor: [178, 60], path: "M178 14 V346 M170 14 H186 M170 346 H186" },
  "Cân nặng": { anchor: [233, 150], path: "M229 96 Q221 112 232 130 Q236 150 241 166 Q232 186 230 206 M311 96 Q319 112 308 130 Q304 150 299 166 Q308 186 310 206" },
  Ngực: { anchor: [232, 130], path: "M232 130 Q270 146 308 130" },
  Eo: { anchor: [241, 166], path: "M241 166 Q270 177 299 166" },
  Mông: { anchor: [230, 206], path: "M230 206 Q270 221 310 206" },
};
const ORDER_PARTS = ["Chiều cao", "Cân nặng", "Ngực", "Eo", "Mông"];

function BodyFigure({ parts }: { parts: Record<string, string> }) {
  const shown = ORDER_PARTS.filter((k) => parts[k]);
  const gap = Math.min(70, 320 / Math.max(shown.length, 1));
  return (
    <svg viewBox="0 0 400 360" role="img" aria-label="Hình minh hoạ độ vừa từng phần cơ thể" className="mt-2 w-full">
      <defs>
        <linearGradient id="body-fill" x1="0" x2="1">
          <stop offset="0" stopColor="#e6e8ec" />
          <stop offset="0.5" stopColor="#f6f7f9" />
          <stop offset="1" stopColor="#e6e8ec" />
        </linearGradient>
      </defs>
      {/* hình người (dáng đứng thẳng, nhìn trước) */}
      <g fill="url(#body-fill)">
        <ellipse cx="270" cy="44" rx="21" ry="26" />
        <path d="M261 66 h18 v20 h-18 z" />
        <path d="M261 84 Q244 90 228 96 Q221 112 232 130 Q236 150 241 166 Q232 186 230 206 Q232 270 242 344 L264 344 L270 236 L276 344 L298 344 Q308 270 310 206 Q308 186 299 166 Q304 150 308 130 Q319 112 312 96 Q296 90 279 84 Z" />
        <path d="M228 98 Q213 104 208 132 L193 206 Q191 217 199 218 L205 211 L220 142 Z" />
        <path d="M312 98 Q327 104 332 132 L347 206 Q349 217 341 218 L335 211 L320 142 Z" />
      </g>
      {shown.map((k, i) => {
        const color = fitColor(parts[k]);
        const y = 14 + i * gap;
        const [ax, ay] = MARKS[k].anchor;
        return (
          <g key={k}>
            <path d={MARKS[k].path} fill="none" stroke={color} strokeWidth={k === "Chiều cao" ? 2.5 : 4} strokeLinecap="round" />
            <line x1="130" y1={y + 30} x2={ax} y2={ay} stroke={color} strokeOpacity="0.45" strokeWidth="1" />
            <text x="8" y={y + 6} fontSize="13" fill="#6b6b6b">
              {k}
            </text>
            <rect x="8" y={y + 15} width="122" height="30" rx="15" fill="#fff" stroke={color} strokeWidth="1.5" />
            <text x="69" y={y + 35} fontSize="13.5" fontWeight="700" fill={color} textAnchor="middle">
              {cap(parts[k])}
            </text>
          </g>
        );
      })}
    </svg>
  );
}
