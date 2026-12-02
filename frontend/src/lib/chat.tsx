"use client";

// Cuộc trò chuyện dùng chung cho mọi trang (thanh bên, thanh trên, trang chủ, trang kết quả).
// - Mỗi cuộc trò chuyện được server lưu lại (id = session_id) và có địa chỉ riêng /c/<id>:
//   tải lại trang, chuyển trang hay mở từ menu trái đều xem lại và hỏi tiếp được.
// - Chủ sở hữu: tài khoản (khi đã đăng nhập) hoặc trình duyệt này (X-Client-Id). Đăng nhập xong thì
//   các cuộc trò chuyện ẩn danh của trình duyệt được chuyển sang tài khoản (POST /conversations/claim).

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import {
  apiFetch,
  streamChat,
  type ConversationDetail,
  type ConversationSummary,
  type ProductCard,
  type SearchQuery,
  type SizeAdvice,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useProfile } from "@/lib/profile";

export type UserMsg = { id: number; role: "user"; text: string; image?: string; hadImage?: boolean };
export type AssistantMsg = {
  id: number;
  role: "assistant";
  text: string;
  status: string | null;
  products: ProductCard[];
  query: SearchQuery | null;
  size: SizeAdvice | null;
  error: string | null;
  done: boolean;
};
export type Message = UserMsg | AssistantMsg;

interface ChatState {
  messages: Message[];
  busy: boolean;
  /** id cuộc trò chuyện đang mở (null = cuộc mới chưa gửi câu nào) */
  conversationId: string | null;
  /** đang tải cuộc trò chuyện từ server / lỗi khi tải */
  loading: boolean;
  loadError: string | null;
  conversations: ConversationSummary[];
  /** Nội dung ô hỏi (dùng chung để nút ở trang chủ / khung chi tiết điền sẵn câu hỏi). */
  draft: string;
  setDraft: (s: string) => void;
  /** Tăng lên mỗi khi cần focus ô hỏi hoặc mở chọn ảnh từ nơi khác (thanh bên, trang chủ). */
  focusTick: number;
  imageTick: number;
  requestFocus: () => void;
  requestImage: () => void;
  send: (text: string, image?: string | null) => Promise<void>;
  newChat: () => void;
  open: (id: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
  refreshConversations: () => Promise<void>;
}

const ChatContext = createContext<ChatState | null>(null);

export function useChat(): ChatState {
  const ctx = useContext(ChatContext);
  if (!ctx) throw new Error("useChat phải nằm trong <ChatProvider>");
  return ctx;
}

export function ChatProvider({ children }: { children: React.ReactNode }) {
  const { token, ready } = useAuth();
  const { profile } = useProfile();
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [draft, setDraft] = useState("");
  const [focusTick, setFocusTick] = useState(0);
  const [imageTick, setImageTick] = useState(0);
  const sessionId = useRef<string | null>(null);
  const nextId = useRef(1);
  const busyRef = useRef(false);
  const tokenRef = useRef(token);
  const profileRef = useRef(profile);
  tokenRef.current = token;
  profileRef.current = profile;

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await apiFetch<ConversationSummary[]>("/conversations", { token: tokenRef.current }));
    } catch {
      /* backend chưa chạy: menu trống, không chặn trang */
    }
  }, []);

  // đăng nhập/đăng xuất -> chuyển cuộc trò chuyện ẩn danh sang tài khoản, tải lại danh sách
  useEffect(() => {
    if (!ready) return;
    (async () => {
      if (token) await apiFetch("/conversations/claim", { method: "POST", token }).catch(() => {});
      await refreshConversations();
    })();
  }, [ready, token, refreshConversations]);

  const patchLast = useCallback((patch: Partial<AssistantMsg> | ((m: AssistantMsg) => Partial<AssistantMsg>)) => {
    setMessages((ms) => {
      const last = ms[ms.length - 1];
      if (!last || last.role !== "assistant") return ms;
      return [...ms.slice(0, -1), { ...last, ...(typeof patch === "function" ? patch(last) : patch) }];
    });
  }, []);

  const send = useCallback(
    async (text: string, image?: string | null) => {
      const q = text.trim();
      if ((!q && !image) || busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      setDraft("");
      setLoadError(null);
      setMessages((ms) => [
        ...ms,
        { id: nextId.current++, role: "user", text: q, image: image ?? undefined },
        { id: nextId.current++, role: "assistant", text: "", status: "Đang hiểu yêu cầu…", products: [], query: null, size: null, error: null, done: false },
      ]);
      await streamChat(
        q,
        sessionId.current,
        {
          onSession: (sid) => {
            sessionId.current = sid;
            setConversationId(sid);
            // đổi địa chỉ sang /c/<id> (không tải lại trang) để tải lại / quay lại vẫn mở đúng cuộc này
            if (window.location.pathname !== `/c/${sid}`) window.history.replaceState(null, "", `/c/${sid}`);
          },
          onStatus: (s) => patchLast({ status: s }),
          onQuery: (query) => patchLast({ query }),
          onSize: (size) => patchLast({ size }),
          // backend đã xếp và đánh mã P1, P2... theo giá tăng dần (SP trùng ảnh/thương hiệu lên đầu) -> giữ nguyên thứ tự
          onProducts: (products) => patchLast({ products, status: "Đang viết nhận xét…" }),
          onDelta: (t) => patchLast((m) => ({ text: m.text + t, status: null })),
          onReset: () => patchLast({ text: "" }),
          onAnswer: (t) => patchLast({ text: t, status: null }),
          onError: (m) => patchLast({ error: m, status: null }),
        },
        { image, token: tokenRef.current, profile: profileRef.current },
      );
      patchLast({ done: true, status: null });
      busyRef.current = false;
      setBusy(false);
      refreshConversations();
    },
    [patchLast, refreshConversations],
  );

  const newChat = useCallback(() => {
    if (busyRef.current) return;
    sessionId.current = null;
    setConversationId(null);
    setMessages([]);
    setDraft("");
    setLoadError(null);
  }, []);

  const open = useCallback(async (id: string) => {
    if (busyRef.current) return;
    setLoading(true);
    setLoadError(null);
    try {
      const c = await apiFetch<ConversationDetail>(`/conversations/${encodeURIComponent(id)}`, { token: tokenRef.current });
      const ms: Message[] = c.messages.map((m) =>
        m.role === "user"
          ? { id: nextId.current++, role: "user", text: m.text, hadImage: !!m.image }
          : { id: nextId.current++, role: "assistant", text: m.text, status: null, products: m.products ?? [], query: m.query, size: m.size, error: null, done: true },
      );
      sessionId.current = c.id;
      setConversationId(c.id);
      setMessages(ms);
    } catch (e) {
      sessionId.current = null;
      setConversationId(id);
      setMessages([]);
      setLoadError(e instanceof Error ? e.message : "Không tải được cuộc trò chuyện");
    } finally {
      setLoading(false);
    }
  }, []);

  const remove = useCallback(
    async (id: string) => {
      await apiFetch(`/conversations/${encodeURIComponent(id)}`, { method: "DELETE", token: tokenRef.current });
      setConversations((cs) => cs.filter((c) => c.id !== id));
      if (sessionId.current === id) newChat();
    },
    [newChat],
  );

  const requestFocus = useCallback(() => setFocusTick((t) => t + 1), []);
  const requestImage = useCallback(() => setImageTick((t) => t + 1), []);

  const value = useMemo<ChatState>(
    () => ({
      messages, busy, conversationId, loading, loadError, conversations, draft, setDraft, focusTick, imageTick,
      requestFocus, requestImage, send, newChat, open, remove, refreshConversations,
    }),
    [messages, busy, conversationId, loading, loadError, conversations, draft, focusTick, imageTick, requestFocus, requestImage, send, newChat, open, remove, refreshConversations],
  );
  return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}
