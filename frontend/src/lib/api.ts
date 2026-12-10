// Gọi backend FastAPI. /chat/stream trả Server-Sent Events qua POST, nên dùng fetch + ReadableStream
// (EventSource của trình duyệt chỉ hỗ trợ GET).

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export type Platform = "tiktok";

export interface ProductCard {
  ref: string;
  platform: Platform;
  item_id: string;
  name: string;
  price: number;
  price_max: number | null;
  price_before_discount: number | null;
  discount_pct: number | null;
  sold: number | null;
  shop_name: string | null;
  image_url: string | null;
  url: string;
  matched_attributes: string[];
  unmatched_attributes: string[];
  in_stock: boolean | null;
  size_info: SizeInfo;
}

/** Thông tin size/kiểu dáng đọc từ TÊN sản phẩm (không phải bảng size của shop). */
export interface SizeInfo {
  fit?: "rộng" | "ôm";
  sizes?: string[];
  freesize?: boolean;
  bigsize?: boolean;
  for_gender?: "nam" | "nữ" | "unisex";
  weight_range?: { min: number | null; max: number | null };
}

/** Điều kiện Agent đã dùng để tìm (ô "Bạn đang tìm"). */
export interface SearchQuery {
  product_type?: string | null;
  gender?: string | null;
  attributes?: string[] | null;
  brand_text?: string | null;
  price_min?: number | null;
  price_max?: number | null;
  sort?: string | null;
}

/** Kết quả tool tư vấn size (ô "Tư vấn size"). */
export interface SizeAdvice {
  ref: string | null;
  name: string | null;
  height_cm: number | null;
  weight_kg: number | null;
  recommended_size: string | null;
  alternative_size: string | null;
  chart_size_by_height: string | null;
  chart_size_by_weight: string | null;
  fit: string | null;
  needs_gender: boolean;
  measurements_source: "saved" | "chat" | null;
  /** nguồn: bảng size của shop (ảnh người dùng gửi) hay bảng size chung */
  source?: string | null;
  /** các size mặc thế nào theo từng phần cơ thể (chỉ có khi đã gửi ảnh bảng size của shop) */
  size_table?: { size: string; parts: Record<string, string>; verdict: string | null }[];
  fit_pref?: string | null;
}

/** Số đo cá nhân để tư vấn size (lưu trên trình duyệt; đăng nhập thì lưu cả vào tài khoản). */
export interface Profile {
  height_cm?: number | null;
  weight_kg?: number | null;
  gender?: "nam" | "nữ" | null;
  fit_pref?: "ôm" | "vừa" | "rộng" | null;
  chest_cm?: number | null;
  waist_cm?: number | null;
  hip_cm?: number | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string;
}

/** Tin nhắn đã lưu ở server (ảnh người dùng gửi không được lưu, chỉ còn cờ `image`). */
export type SavedMessage =
  | { role: "user"; text: string; image?: boolean }
  | { role: "assistant"; text: string; products: ProductCard[]; query: SearchQuery | null; size: SizeAdvice | null };

export interface ConversationDetail extends ConversationSummary {
  messages: SavedMessage[];
}

// Mã ngẫu nhiên của trình duyệt này: để server nhận ra cuộc trò chuyện của người chưa đăng nhập.
const CLIENT_KEY = "clickbuy.client";
let clientId: string | null = null;
export function getClientId(): string {
  if (clientId) return clientId;
  try {
    clientId = localStorage.getItem(CLIENT_KEY);
    if (!clientId) {
      clientId = crypto.randomUUID().replace(/-/g, "");
      localStorage.setItem(CLIENT_KEY, clientId);
    }
  } catch {
    clientId = clientId ?? crypto.randomUUID().replace(/-/g, "");  // chặn localStorage: chỉ nhớ trong tab
  }
  return clientId;
}

export interface StreamHandlers {
  onSession?: (sessionId: string) => void;
  onStatus?: (text: string) => void;
  onProducts?: (products: ProductCard[]) => void;
  onDelta?: (text: string) => void; // từng mảnh chữ (stream)
  onReset?: () => void; // xoá chữ đã stream
  onQuery?: (q: SearchQuery) => void;
  onSize?: (a: SizeAdvice) => void;
  onAnswer?: (text: string, model: string | null) => void;
  onError?: (message: string) => void;
}

/** Gửi 1 câu hỏi, gọi handler theo từng sự kiện. Kết thúc khi server gửi "done" hoặc mất kết nối. */
export async function streamChat(
  message: string,
  sessionId: string | null,
  handlers: StreamHandlers,
  opts: { image?: string | null; token?: string | null; profile?: Profile | null; signal?: AbortSignal } = {},
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Client-Id": getClientId(),
        ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
      },
      body: JSON.stringify({ message, session_id: sessionId, image: opts.image ?? null, profile: opts.profile ?? null }),
      signal: opts.signal,
    });
  } catch {
    handlers.onError?.("Không kết nối được máy chủ. Kiểm tra backend đang chạy.");
    return;
  }
  if (!res.ok || !res.body) {
    let detail = "";
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : "";
    } catch {
      /* không có body JSON */
    }
    handlers.onError?.(detail || (res.status === 422 ? "Câu hỏi trống hoặc quá dài (tối đa 500 ký tự)." : `Lỗi máy chủ (${res.status}).`));
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    // mỗi sự kiện SSE kết thúc bằng 1 dòng trống
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      if (dispatch(block, handlers)) return;
    }
  }
}

function dispatch(block: string, h: StreamHandlers): boolean {
  let event = "message";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event: ")) event = line.slice(7);
    else if (line.startsWith("data: ")) data += line.slice(6);
  }
  const payload = data ? JSON.parse(data) : {};
  switch (event) {
    case "session": h.onSession?.(payload.session_id); break;
    case "status": h.onStatus?.(payload.text); break;
    case "products": h.onProducts?.(payload.products); break;
    case "delta": h.onDelta?.(payload.text); break;
    case "reset": h.onReset?.(); break;
    case "query": h.onQuery?.(payload.query); break;
    case "size": h.onSize?.(payload.advice); break;
    case "answer": h.onAnswer?.(payload.text, payload.model ?? null); break;
    case "error": h.onError?.(payload.message); break;
    case "done": return true;
  }
  return false;
}

export function formatVnd(v: number | null | undefined): string {
  return v ? `${v.toLocaleString("vi-VN")}đ` : "—";
}

export function formatPrice(p: Pick<ProductCard, "price" | "price_max">): string {
  return p.price_max && p.price_max !== p.price
    ? `${formatVnd(p.price)} – ${formatVnd(p.price_max)}`
    : formatVnd(p.price);
}

/** Thu nhỏ ảnh trong trình duyệt trước khi gửi (ảnh điện thoại thường 3–10 MB). Trả data URL JPEG. */
export async function resizeImage(file: File, maxSide = 1280, quality = 0.85): Promise<string> {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("Chỉ hỗ trợ ảnh JPG, PNG hoặc WebP");
  }
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", quality);
}

// ---------- Tài khoản + watchlist (cần token JWT, gửi qua header Authorization) ----------

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Gọi API JSON. Lỗi -> ApiError với thông báo tiếng Việt lấy từ `detail` của FastAPI. */
export async function apiFetch<T>(path: string, opts: { method?: string; body?: unknown; token?: string | null } = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: opts.method ?? "GET",
      headers: {
        "X-Client-Id": getClientId(),
        ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(opts.token ? { Authorization: `Bearer ${opts.token}` } : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Không kết nối được máy chủ. Kiểm tra backend đang chạy.");
  }
  if (res.status === 204) return undefined as T;
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    /* body rỗng */
  }
  if (!res.ok) throw new ApiError(res.status, errorMessage(res.status, data));
  return data as T;
}

function errorMessage(status: number, data: unknown): string {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  // 422 của FastAPI: detail là danh sách lỗi theo trường
  if (Array.isArray(detail)) {
    const field = String(detail[0]?.loc?.at(-1) ?? "");
    if (field === "email") return "Email không hợp lệ.";
    if (field === "password") return "Mật khẩu phải dài 8–72 ký tự.";
    if (field === "target_price") return "Giá mục tiêu phải lớn hơn 0.";
    if (field === "min_drop_pct") return "Mức giảm phải từ 1% đến 90%.";
    return "Dữ liệu không hợp lệ.";
  }
  return `Lỗi máy chủ (${status}).`;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  email: string;
}

export interface WatchItem {
  id: number;
  platform: Platform;
  item_id: string;
  name: string;
  url: string;
  image_url: string | null;
  price: number;
  price_at_add: number;
  change_pct: number; // âm = đã giảm so với lúc bắt đầu theo dõi
  target_price: number | null;
  min_drop_pct: number;
  last_checked_at: string;
  created_at: string;
}

export const DEFAULT_DROP_PCT = 10;

export interface PricePoint {
  price: number;
  recorded_at: string;
}

export interface ProductDetail {
  platform: Platform;
  item_id: string;
  name: string;
  price: number;
  price_max: number | null;
  sold: number | null;
  shop_name: string | null;
  image_url: string | null;
  url: string;
  last_crawled_at: string;
  price_history: PricePoint[];
}

export function fetchProduct(platform: Platform, itemId: string): Promise<ProductDetail> {
  return apiFetch<ProductDetail>(`/products/${encodeURIComponent(platform)}/${encodeURIComponent(itemId)}`);
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return `${d.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })} · ${d.toLocaleDateString("vi-VN", { day: "2-digit", month: "2-digit" })}`;
}
