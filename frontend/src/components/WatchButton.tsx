"use client";

import Link from "next/link";
import { useState } from "react";
import { HeartIcon } from "@/components/Icons";
import { DEFAULT_DROP_PCT, type Platform } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/**
 * Nút "Theo dõi giá".
 * - Chưa đăng nhập -> mở hộp thoại đăng nhập, xong thì tự thêm vào danh sách theo dõi.
 * - Thêm với điều kiện mặc định (báo khi giảm >= 10%); chỉnh giá mục tiêu ở trang /watchlist.
 * - Đang theo dõi -> bấm lần nữa để bỏ theo dõi.
 */
export default function WatchButton({
  platform,
  itemId,
  label = "short",
  className = "",
}: {
  platform: Platform;
  itemId: string;
  /** "icon": chỉ hình trái tim (bảng sản phẩm, để cột tên rộng hơn) */
  label?: "short" | "long" | "icon";
  className?: string;
}) {
  const { email, watchOf, watch, unwatch, requireLogin } = useAuth();
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; error?: boolean } | null>(null);
  const current = email ? watchOf(platform, itemId) : undefined;

  async function run(fn: () => Promise<unknown>, ok: string | null) {
    setBusy(true);
    setNote(null);
    try {
      await fn();
      if (ok) setNote({ text: ok });
    } catch (e) {
      setNote({ text: e instanceof Error ? e.message : "Có lỗi xảy ra", error: true });
    } finally {
      setBusy(false);
    }
  }

  function onClick() {
    if (current) return run(() => unwatch(current.id), null);
    const ok = `Sẽ báo qua email khi giảm ≥${DEFAULT_DROP_PCT}%.`;
    if (!email) return requireLogin((token) => run(() => watch(platform, itemId, token), ok));
    return run(() => watch(platform, itemId), ok);
  }

  const text = busy ? "Đang lưu…" : current ? (label === "long" ? "Đang theo dõi giá" : "Đang theo dõi") : label === "long" ? "Theo dõi giá" : "Theo dõi";
  if (label === "icon") {
    return (
      <button
        onClick={onClick}
        disabled={busy}
        aria-pressed={!!current}
        aria-label={current ? "Đang theo dõi giá — bấm để bỏ theo dõi" : "Theo dõi giá"}
        title={note?.error ? note.text : current ? "Đang theo dõi giá — bấm để bỏ theo dõi" : `Theo dõi giá, email khi giảm ≥${DEFAULT_DROP_PCT}%`}
        className={`btn btn-secondary w-[34px] shrink-0 px-0 ${current ? "!bg-soft" : ""} ${note?.error ? "!text-danger" : ""} ${className}`}
      >
        <HeartIcon size={16} filled={!!current} className="shrink-0" />
      </button>
    );
  }
  return (
    <div className={`relative flex flex-col ${className}`}>
      <button
        onClick={onClick}
        disabled={busy}
        aria-pressed={!!current}
        title={current ? "Bỏ theo dõi" : "Theo dõi giá, nhận email khi giảm"}
        className={`btn btn-secondary w-full ${current ? "!bg-soft" : ""}`}
      >
        <HeartIcon size={15} filled={!!current} className="shrink-0" />
        {text}
      </button>
      {note && (
        <p className={`mt-1 text-xs ${note.error ? "text-danger" : "text-muted"}`}>
          {note.text}
          {!note.error && (
            <>
              {" "}
              <Link href="/watchlist" className="font-semibold text-ink underline">
                Chỉnh
              </Link>
            </>
          )}
        </p>
      )}
    </div>
  );
}
