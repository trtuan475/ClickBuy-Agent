"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { BellIcon, HistoryIcon, SearchIcon, TrendIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { useProfile } from "@/lib/profile";

export default function TopBar() {
  return (
    <header className="sticky top-0 z-30 flex h-[64px] items-center justify-between gap-4 border-b-2 border-ink bg-bg px-7">
      <GlobalSearch />
      <div className="flex shrink-0 items-center gap-2">
        <Account />
      </div>
    </header>
  );
}

function GlobalSearch() {
  const router = useRouter();
  const { conversations } = useChat();
  const { items } = useAuth();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
        setOpen(true);
      }
    };
    const onDown = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, []);

  const needle = q.trim().toLowerCase();
  const hitRecents = useMemo(() => conversations.filter((c) => c.title.toLowerCase().includes(needle)).slice(0, 6), [conversations, needle]);
  const hitWatch = useMemo(
    () => (items ?? []).filter((w) => w.name.toLowerCase().includes(needle)).slice(0, 5),
    [items, needle],
  );

  function openConversation(id: string) {
    setOpen(false);
    setQ("");
    router.push(`/c/${id}`);
  }

  return (
    <div ref={box} className="relative w-full max-w-[440px]">
      <label className="flex h-10 items-center gap-2 rounded-full border-2 border-ink bg-white px-3.5 focus-within:shadow-stamp-sm">
        <SearchIcon size={16} className="text-muted" />
        <span className="sr-only">Tìm trong lịch sử và danh sách theo dõi</span>
        <input
          ref={input}
          type="search"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => e.key === "Escape" && (setOpen(false), input.current?.blur())}
          placeholder="Tìm trong lịch sử và danh sách theo dõi"
          className="min-w-0 flex-1 bg-transparent text-[13px] text-ink outline-none focus-visible:outline-none placeholder:text-muted"
        />
        <kbd className="rounded-md border border-ink px-1.5 py-0.5 font-sans text-[11px] font-semibold text-ink">⌘ K</kbd>
      </label>
      {open && (
        <div className="card absolute left-0 right-0 top-11 z-40 max-h-[420px] overflow-y-auto p-2 text-ink">
          {hitRecents.length === 0 && hitWatch.length === 0 ? (
            <p className="px-3 py-4 text-center text-[13px] text-muted">
              {conversations.length === 0 && !items?.length ? "Chưa có cuộc trò chuyện hoặc sản phẩm đang theo dõi." : "Không tìm thấy kết quả."}
            </p>
          ) : (
            <>
              {hitRecents.length > 0 && <p className="px-3 pb-1 pt-2 text-xs font-semibold text-muted">Cuộc trò chuyện</p>}
              {hitRecents.map((c) => (
                <button key={c.id} onClick={() => openConversation(c.id)} className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-[13px] hover:bg-soft2">
                  <HistoryIcon size={16} className="shrink-0 text-subtle" />
                  <span className="truncate">{c.title}</span>
                </button>
              ))}
              {hitWatch.length > 0 && <p className="px-3 pb-1 pt-2 text-xs font-semibold text-muted">Đang theo dõi giá</p>}
              {hitWatch.map((w) => (
                <Link
                  key={w.id}
                  href={`/watchlist?item=${w.id}`}
                  onClick={() => setOpen(false)}
                  className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-[13px] hover:bg-soft2"
                >
                  <TrendIcon size={16} className="shrink-0 text-subtle" />
                  <span className="truncate">{w.name}</span>
                </Link>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function Account() {
  const { ready, email, items, requireLogin, logout } = useAuth();
  const { openEditor } = useProfile();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  if (!ready) return null;
  if (!email) {
    return (
      <button onClick={() => requireLogin()} className="btn btn-secondary">
        Đăng nhập
      </button>
    );
  }
  return (
    <>
      <Link href="/watchlist" aria-label="Theo dõi giá" title="Theo dõi giá" className="btn btn-secondary w-9 !px-0">
        <BellIcon />
      </Link>
      <div ref={box} className="relative">
        <button
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="btn btn-secondary !pl-1 !pr-3"
        >
          <span aria-hidden className="flex h-7 w-7 items-center justify-center rounded-lg bg-yellow text-[13px] font-bold uppercase text-ink">
            {email[0]}
          </span>
          <span className="text-[13px] font-semibold text-ink">Tài khoản</span>
        </button>
        {open && (
          <div className="card absolute right-0 top-11 z-40 w-60 p-1.5 text-ink">
            <p className="truncate px-3 py-2 text-xs text-muted" title={email}>
              {email}
            </p>
            <Link href="/watchlist" onClick={() => setOpen(false)} className="flex items-center justify-between rounded-xl px-3 py-2 text-[13px] hover:bg-soft2">
              Theo dõi giá
              {items && items.length > 0 && <span className="tag">{items.length}</span>}
            </Link>
            <button
              onClick={() => {
                setOpen(false);
                openEditor();
              }}
              className="block w-full rounded-xl px-3 py-2 text-left text-[13px] hover:bg-soft2"
            >
              Số đo của bạn
            </button>
            <button
              onClick={() => {
                setOpen(false);
                logout();
              }}
              className="block w-full rounded-xl px-3 py-2 text-left text-[13px] hover:bg-soft2"
            >
              Đăng xuất
            </button>
          </div>
        )}
      </div>
    </>
  );
}
