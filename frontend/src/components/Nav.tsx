"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { CameraIcon, CloseIcon, HomeIcon, PencilIcon, RulerIcon, TrendIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { profileText, useProfile } from "@/lib/profile";

const item = "flex min-h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[13px] text-ink";
const on = `${item} bg-white font-semibold shadow-[0_1px_0_rgba(26,26,26,0.07)]`;
const off = `${item} font-medium hover:bg-[#e3e3e3]`;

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
    <nav aria-label="Điều hướng chính" className="sticky top-14 flex h-[calc(100dvh-56px)] w-60 shrink-0 flex-col gap-0.5 overflow-y-auto bg-nav px-2 py-3">
      <button
        onClick={() => {
          newChat();
          router.push("/new");
          requestFocus();
        }}
        disabled={busy}
        className={inNew ? on : off}
        title="Bắt đầu cuộc trò chuyện mới"
      >
        <PencilIcon />
        Cuộc trò chuyện mới
      </button>
      <button onClick={goHome} disabled={busy} className={inHome ? on : off}>
        <HomeIcon />
        Trang chủ
      </button>
      <Link href="/watchlist" className={path === "/watchlist" ? on : off}>
        <TrendIcon />
        <span className="flex-1">Theo dõi giá</span>
        {email && items && items.length > 0 && (
          <span className="flex h-5 min-w-5 items-center justify-center rounded-md bg-[#e3e3e3] px-1.5 text-xs font-semibold">{items.length}</span>
        )}
      </Link>
      <button
        onClick={() => {
          if (path !== "/" || conversationId) goHome();
          requestImage();
        }}
        disabled={busy}
        className={off}
      >
        <CameraIcon />
        Tìm bằng ảnh
      </button>
      <button onClick={openEditor} className={off} title="Số đo để tư vấn size">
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
          <div key={c.id} className={`group flex items-center rounded-lg ${c.id === conversationId ? "bg-white shadow-[0_1px_0_rgba(26,26,26,0.07)]" : "hover:bg-[#e3e3e3]"}`}>
            <Link
              href={`/c/${c.id}`}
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
              className="mr-1 hidden h-6 w-6 shrink-0 items-center justify-center rounded-md text-muted hover:bg-white hover:text-danger group-hover:flex"
            >
              <CloseIcon size={14} />
            </button>
          </div>
        ))
      )}

      <div className="flex-1" />
      <p className="mx-1 mt-2 rounded-[10px] bg-soft2 p-3 text-xs leading-relaxed text-muted">
        Sản phẩm, giá và lượt bán lấy từ TikTok Shop, cập nhật mỗi ngày.
      </p>
    </nav>
  );
}
