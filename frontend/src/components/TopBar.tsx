"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { BellIcon, HistoryIcon, LogoMark, SearchIcon, TrendIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { useProfile } from "@/lib/profile";

/** Thanh trên: logo, ô tìm trong lịch sử + danh sách theo dõi (⌘K), tài khoản. */
export default function TopBar() {
  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-4 bg-top pl-4 pr-3 text-[#e3e3e3]">
      <Link href="/" className="flex w-[228px] shrink-0 items-center gap-2.5 text-white">
        <LogoMark size={30} />
        <span className="text-[15px] font-bold tracking-tight">ClickBuy</span>
      </Link>
      <div className="flex flex-1 justify-center">
        <GlobalSearch />
      </div>
      <div className="flex w-[228px] shrink-0 items-center justify-end gap-1.5">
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
    <div ref={box} className="relative w-full max-w-[520px]">
      <label className="flex h-9 items-center gap-2 rounded-[10px] border border-[#4a4a4a] bg-[#303030] px-2.5">
        <SearchIcon size={16} className="text-[#b5b5b5]" />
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
          className="min-w-0 flex-1 bg-transparent text-[13px] text-white outline-none placeholder:text-[#b5b5b5]"
        />
        <kbd className="rounded-md bg-[#4a4a4a] px-1.5 py-0.5 font-sans text-[11px] font-semibold text-[#e3e3e3]">⌘ K</kbd>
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
      <button onClick={() => requireLogin()} className="btn bg-white text-top hover:bg-[#e3e3e3]">
        Đăng nhập
      </button>
    );
  }
  return (
    <>
      <Link href="/watchlist" aria-label="Theo dõi giá" title="Theo dõi giá" className="flex h-9 w-9 items-center justify-center rounded-lg text-[#e3e3e3] hover:bg-[#303030]">
        <BellIcon />
      </Link>
      <div ref={box} className="relative">
        <button
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="flex h-9 items-center gap-2 rounded-[10px] bg-[#303030] pl-1 pr-2.5 hover:bg-[#3a3a3a]"
        >
          <span aria-hidden className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#e3e3e3] text-[13px] font-bold uppercase text-top">
            {email[0]}
          </span>
          <span className="text-[13px] font-semibold text-white">Tài khoản</span>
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
