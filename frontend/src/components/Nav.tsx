"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { CameraIcon, CloseIcon, HomeIcon, LogoMark, PlusIcon, RulerIcon, TrendIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { profileText, useProfile } from "@/lib/profile";

const item = "side-link flex min-h-10 w-full items-center gap-2.5 rounded-[10px] border-2 border-transparent px-2.5 py-1.5 text-left text-sm font-medium";

/** Menu trái: trang chủ, theo dõi giá, tìm bằng ảnh, số đo, danh sách cuộc trò chuyện đã lưu. */
export default function Nav() {
  const path = usePathname();
  const router = useRouter();
  const { conversations, conversationId, busy, newChat, remove, requestImage, requestFocus } = useChat();
  const { email, items } = useAuth();
  const { profile, openEditor } = useProfile();
  const inHome = path === "/" && !conversationId;
  const inNew = path === "/new" && !conversationId;

  function goHome() {
    newChat();
    router.push("/");
  }

  async function del(id: string, title: string) {
    if (!window.confirm(`Xoá cuộc trò chuyện “${title}”? Không khôi phục được.`)) return;
    try {
      await remove(id);
      if (id === conversationId) router.push("/");
    } catch (e) {
      window.alert(e instanceof Error ? e.message : "Không xoá được");
    }
  }

  return (
    <nav aria-label="Điều hướng chính" className="sticky top-0 flex h-dvh flex-col gap-1 overflow-y-auto border-r-2 border-ink bg-bg px-3.5 py-[18px]">
      <button onClick={goHome} disabled={busy} aria-label="ClickBuy – Trang chủ" className="mb-4 flex items-center gap-2.5 px-1.5 text-left font-display text-[22px] font-black tracking-tight">
        <span className="overflow-hidden rounded-[9px] border-2 border-ink"><LogoMark size={32} /></span>
        ClickBuy
      </button>
      <button
        onClick={() => {
          newChat();
          router.push("/new");
          requestFocus();
        }}
        disabled={busy}
        aria-current={inNew ? "page" : undefined}
        className="btn btn-yellow mb-3 min-h-11 w-full !whitespace-normal rounded-xl !px-2 text-left shadow-stamp-sm"
        title="Bắt đầu cuộc trò chuyện mới"
      >
        <PlusIcon />
        Cuộc trò chuyện mới
      </button>
      <button onClick={goHome} disabled={busy} aria-current={inHome ? "page" : undefined} className={item}>
        <HomeIcon />
        Trang chủ
      </button>
      <Link href="/watchlist" aria-current={path === "/watchlist" ? "page" : undefined} className={item}>
        <TrendIcon />
        <span className="flex-1">Theo dõi giá</span>
        {email && items && items.length > 0 && (
          <span className="flex h-5 min-w-5 items-center justify-center rounded-md bg-yellow text-ink px-1.5 text-xs font-semibold">{items.length}</span>
        )}
      </Link>
      <button
        onClick={() => {
          if (path !== "/" || conversationId) goHome();
          requestImage();
        }}
        disabled={busy}
        className={item}
      >
        <CameraIcon />
        Tìm bằng ảnh
      </button>
      <button onClick={openEditor} className={item} title="Số đo để tư vấn size">
        <RulerIcon />
        <span className="flex min-w-0 flex-1 flex-col">
          <span>Số đo của bạn</span>
          <span className="truncate text-xs font-normal text-muted">{profileText(profile)}</span>
        </span>
      </button>

      <p className="mb-1 mt-5 px-2.5 text-xs font-semibold text-muted">Cuộc trò chuyện</p>
      {conversations.length === 0 ? (
        <p className="px-2.5 text-xs leading-relaxed text-muted">Các cuộc trò chuyện của bạn sẽ được lưu ở đây.</p>
      ) : (
        conversations.map((c) => (
          <div key={c.id} className={`group flex items-center rounded-lg ${c.id === conversationId ? "bg-white ring-1 ring-ink" : "hover:bg-white"}`}>
            <Link
              href={`/c/${c.id}`}
              aria-current={c.id === conversationId ? "page" : undefined}
              aria-disabled={busy}
              onClick={(e) => busy && e.preventDefault()}
              title={c.title}
              className={`min-w-0 flex-1 truncate py-[7px] pl-2.5 text-[13px] ${c.id === conversationId ? "font-semibold text-ink" : "text-muted hover:text-ink"}`}
            >
              {c.title}
            </Link>
            <button
              onClick={() => del(c.id, c.title)}
              disabled={busy}
              aria-label={`Xoá cuộc trò chuyện ${c.title}`}
              title="Xoá"
              className="mr-1 hidden h-6 w-6 shrink-0 items-center justify-center rounded-md text-muted hover:bg-white hover:text-danger group-hover:flex group-focus-within:flex"
            >
              <CloseIcon size={14} />
            </button>
          </div>
        ))
      )}

      <div className="flex-1" />
      <p className="mt-2 border-t-2 border-dashed border-line2 px-1.5 pt-3 text-xs leading-relaxed text-muted">
        Sản phẩm, giá và lượt bán từ TikTok Shop.
      </p>
    </nav>
  );
}
