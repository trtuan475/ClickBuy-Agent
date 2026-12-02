"use client";

import { useEffect, useRef, useState } from "react";
import { CloseIcon, LogoMark } from "@/components/Icons";

/** Hộp thoại đăng nhập / đăng ký (dạng modal để không mất cuộc trò chuyện đang mở). */
export default function AuthDialog({
  onSubmit,
  onClose,
}: {
  onSubmit: (mode: "login" | "register", email: string, password: string) => Promise<void>;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const emailInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    emailInput.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (mode === "register" && password.length < 8) {
      setError("Mật khẩu phải dài ít nhất 8 ký tự.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onSubmit(mode, email.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Có lỗi xảy ra");
      setBusy(false);
    }
  }

  const isLogin = mode === "login";
  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center bg-[rgba(26,26,26,0.35)] px-4"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="flex flex-col items-center gap-5">
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="auth-title"
          className="flex w-[440px] flex-col gap-5 rounded-3xl bg-white p-9"
          style={{ boxShadow: "0 0 0 1px var(--line2), 0 6px 20px rgba(0,0,0,0.07)" }}
        >
          <div className="flex items-center gap-2.5">
            <LogoMark size={32} />
            <span className="flex-1 text-base font-bold">ClickBuy</span>
            <button onClick={onClose} aria-label="Đóng" className="-mr-2 flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-soft hover:text-ink">
              <CloseIcon />
            </button>
          </div>
          <div className="flex flex-col gap-1">
            <h2 id="auth-title" className="text-[28px] font-semibold tracking-[-0.02em]">
              {isLogin ? "Đăng nhập" : "Tạo tài khoản"}
            </h2>
            <p className="text-sm text-muted">{isLogin ? "để tiếp tục với danh sách theo dõi giá" : "để theo dõi giá và nhận email khi giảm"}</p>
          </div>

          <form onSubmit={submit} className="flex flex-col gap-3.5">
            <label className="flex flex-col gap-1.5 text-[13px] font-medium">
              Email
              <input
                ref={emailInput}
                type="email"
                required
                autoComplete="email"
                placeholder="ban@email.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="field h-11"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-[13px] font-medium">
              Mật khẩu
              <input
                type="password"
                required
                minLength={isLogin ? undefined : 8}
                maxLength={72}
                autoComplete={isLogin ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="field h-11"
              />
              {!isLogin && <span className="text-xs font-normal text-muted">Ít nhất 8 ký tự.</span>}
            </label>
            {error && (
              <p role="alert" className="rounded-xl bg-[#fdecea] px-3 py-2 text-[13px] text-danger">
                {error}
              </p>
            )}
            <button type="submit" disabled={busy} className="btn btn-primary mt-1 min-h-11 text-sm">
              {busy ? "Đang xử lý…" : isLogin ? "Đăng nhập" : "Tạo tài khoản"}
            </button>
          </form>

          <div className="flex items-center gap-2.5 text-xs text-subtle">
            <span className="h-px flex-1 bg-line" />
            hoặc
            <span className="h-px flex-1 bg-line" />
          </div>
          <p className="text-center text-[13px] text-muted">
            {isLogin ? "Chưa có tài khoản? " : "Đã có tài khoản? "}
            <button
              type="button"
              onClick={() => {
                setMode(isLogin ? "register" : "login");
                setError(null);
              }}
              className="px-0.5 py-1 font-semibold text-ink underline"
            >
              {isLogin ? "Đăng ký" : "Đăng nhập"}
            </button>
          </p>
        </div>
        <p className="text-xs text-white/90">ClickBuy chỉ dùng email để gửi thông báo giá.</p>
      </div>
    </div>
  );
}
