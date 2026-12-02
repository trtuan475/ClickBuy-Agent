"use client";

// Trạng thái đăng nhập + watchlist dùng chung cho mọi trang.
// - Token JWT lưu trong localStorage để giữ đăng nhập sau khi tải lại trang (hết hạn sau 7 ngày, do backend quy định).
// - Danh sách đang theo dõi được tải 1 lần sau khi đăng nhập, để thẻ sản phẩm biết hiện "Đang theo dõi".
// - Cần đăng nhập (vd bấm "Theo dõi giá" khi chưa đăng nhập) -> mở hộp thoại, đăng nhập xong chạy tiếp việc đang dở.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import AuthDialog from "@/components/AuthDialog";
import { ApiError, apiFetch, DEFAULT_DROP_PCT, type Platform, type TokenResponse, type WatchItem } from "@/lib/api";

const STORAGE_KEY = "clickbuy.auth";

interface AuthState {
  ready: boolean; // đã đọc xong localStorage (tránh nháy "Đăng nhập" khi đang tải)
  email: string | null;
  token: string | null;
  items: WatchItem[] | null; // null = chưa tải
  itemsError: string | null;
  /** Mở hộp thoại đăng nhập; `then` chạy sau khi đăng nhập thành công. */
  requireLogin: (then?: (token: string) => void) => void;
  submitAuth: (mode: "login" | "register", email: string, password: string) => Promise<void>;
  logout: () => void;
  reloadItems: () => Promise<void>;
  watchOf: (platform: Platform, itemId: string) => WatchItem | undefined;
  watch: (platform: Platform, itemId: string, token?: string) => Promise<WatchItem>;
  updateWatch: (id: number, patch: { target_price?: number | null; min_drop_pct?: number }) => Promise<void>;
  unwatch: (id: number) => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth phải nằm trong <AuthProvider>");
  return ctx;
}

function readStored(): { token: string; email: string } | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function writeStored(v: { token: string; email: string } | null) {
  try {
    if (v) localStorage.setItem(STORAGE_KEY, JSON.stringify(v));
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* chế độ ẩn danh chặn localStorage: vẫn dùng được, chỉ không nhớ sau khi tải lại */
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);
  const [items, setItems] = useState<WatchItem[] | null>(null);
  const [itemsError, setItemsError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const pending = useRef<((token: string) => void) | null>(null);

  const logout = useCallback(() => {
    writeStored(null);
    setToken(null);
    setEmail(null);
    setItems(null);
  }, []);

  // Token hết hạn / không hợp lệ -> backend trả 401 -> đăng xuất và hỏi đăng nhập lại
  const handle401 = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) {
        logout();
        setDialogOpen(true);
      }
      throw e;
    },
    [logout],
  );

  const loadItems = useCallback(async (tk: string) => {
    setItemsError(null);
    try {
      setItems(await apiFetch<WatchItem[]>("/watchlist", { token: tk }));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        logout();
        return;
      }
      setItemsError(e instanceof Error ? e.message : "Không tải được danh sách theo dõi");
    }
  }, [logout]);

  useEffect(() => {
    const s = readStored();
    if (s) {
      setToken(s.token);
      setEmail(s.email);
      loadItems(s.token);
    }
    setReady(true);
  }, [loadItems]);

  const requireLogin = useCallback((then?: (token: string) => void) => {
    pending.current = then ?? null;
    setDialogOpen(true);
  }, []);

  const submitAuth = useCallback(
    async (mode: "login" | "register", em: string, password: string) => {
      const res = await apiFetch<TokenResponse>(`/auth/${mode}`, { method: "POST", body: { email: em, password } });
      writeStored({ token: res.access_token, email: res.email });
      setToken(res.access_token);
      setEmail(res.email);
      setDialogOpen(false);
      await loadItems(res.access_token);
      const then = pending.current;
      pending.current = null;
      then?.(res.access_token);
    },
    [loadItems],
  );

  const watchOf = useCallback(
    (platform: Platform, itemId: string) => items?.find((w) => w.platform === platform && w.item_id === itemId),
    [items],
  );

  const watch = useCallback(
    async (platform: Platform, itemId: string, tk?: string) => {
      const w = await apiFetch<WatchItem>("/watchlist", {
        method: "POST",
        token: tk ?? token,
        body: { platform, item_id: itemId, min_drop_pct: DEFAULT_DROP_PCT },
      }).catch(handle401);
      setItems((xs) => [w, ...(xs ?? []).filter((x) => x.id !== w.id)]);
      return w;
    },
    [token, handle401],
  );

  const updateWatch = useCallback(
    async (id: number, patch: { target_price?: number | null; min_drop_pct?: number }) => {
      const w = await apiFetch<WatchItem>(`/watchlist/${id}`, { method: "PATCH", token, body: patch }).catch(handle401);
      setItems((xs) => (xs ?? []).map((x) => (x.id === id ? w : x)));
    },
    [token, handle401],
  );

  const unwatch = useCallback(
    async (id: number) => {
      await apiFetch<void>(`/watchlist/${id}`, { method: "DELETE", token }).catch(handle401);
      setItems((xs) => (xs ?? []).filter((x) => x.id !== id));
    },
    [token, handle401],
  );

  const reloadItems = useCallback(async () => {
    if (token) await loadItems(token);
  }, [token, loadItems]);

  const value = useMemo<AuthState>(
    () => ({ ready, email, token, items, itemsError, requireLogin, submitAuth, logout, reloadItems, watchOf, watch, updateWatch, unwatch }),
    [ready, email, token, items, itemsError, requireLogin, submitAuth, logout, reloadItems, watchOf, watch, updateWatch, unwatch],
  );

  return (
    <AuthContext.Provider value={value}>
      {children}
      {dialogOpen && (
        <AuthDialog
          onSubmit={submitAuth}
          onClose={() => {
            pending.current = null;
            setDialogOpen(false);
          }}
        />
      )}
    </AuthContext.Provider>
  );
}
