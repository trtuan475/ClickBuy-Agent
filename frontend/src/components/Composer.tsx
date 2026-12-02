"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowRightIcon, ArrowUpIcon, HistoryIcon, LogoMark, PlusIcon } from "@/components/Icons";
import { resizeImage } from "@/lib/api";
import { useChat } from "@/lib/chat";

export const SUGGESTIONS = [
  "Áo phao khoảng 500k",
  "Váy đen đi tiệc khoảng 400k",
  "Quần jean nữ ống rộng dưới 300k",
  "Áo thun form rộng bán chạy nhất",
  "Túi xách nữ đi làm dưới 400k",
];

// Lần yêu cầu focus / mở chọn ảnh đã xử lý (yêu cầu có thể đến trước khi ô hỏi kịp hiện, vd từ trang khác)
let doneFocus = 0;
let doneImage = 0;

/** Ô "Hỏi ClickBuy": nút gửi chỉ hiện khi đã nhập chữ hoặc chọn ảnh; gợi ý hiện khi bấm vào ô (trang chủ). */
export default function Composer({ variant }: { variant: "home" | "chat" }) {
  const router = useRouter();
  const { draft, setDraft, send, busy, conversations, focusTick, imageTick } = useChat();
  const [image, setImage] = useState<string | null>(null);
  const [imageError, setImageError] = useState<string | null>(null);
  const [focused, setFocused] = useState(false);
  const [recentOpen, setRecentOpen] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const recentBox = useRef<HTMLDivElement>(null);
  const home = variant === "home";

  useEffect(() => {
    if (focusTick > doneFocus) {
      doneFocus = focusTick;
      const el = area.current;
      el?.focus();
      el?.setSelectionRange(el.value.length, el.value.length);
    }
  }, [focusTick]);
  useEffect(() => {
    if (imageTick > doneImage) {
      doneImage = imageTick;
      file.current?.click();
    }
  }, [imageTick]);

  // ô tự cao theo nội dung (tối đa ~6 dòng)
  useEffect(() => {
    const el = area.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [draft]);

  useEffect(() => {
    if (!recentOpen) return;
    const close = (e: MouseEvent) => !recentBox.current?.contains(e.target as Node) && setRecentOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [recentOpen]);

  async function pick(f: File | undefined) {
    setImageError(null);
    if (!f) return;
    try {
      setImage(await resizeImage(f));
      area.current?.focus();
    } catch (e) {
      setImageError(e instanceof Error ? e.message : "Không đọc được ảnh");
    } finally {
      if (file.current) file.current.value = "";
    }
  }

  function submit() {
    if (busy || (!draft.trim() && !image)) return;
    const img = image;
    setImage(null);
    send(draft, img);
  }

  const canSend = !!draft.trim() || !!image;
  const showSuggestions = home && focused && !draft.trim() && !image;

  return (
    <div className="relative w-full">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className={`flex flex-col gap-2 rounded-3xl bg-white ${home ? "pb-3 pl-5 pr-3.5 pt-[18px]" : "pb-2.5 pl-[18px] pr-3 pt-3.5"}`}
        style={{ boxShadow: "0 0 0 1px var(--line2), 0 6px 20px rgba(0,0,0,0.07)" }}
      >
        {(image || imageError) && (
          <div className="flex items-center gap-2">
            {image && (
              <span className="relative">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={image} alt="Ảnh sẽ gửi" className="h-16 w-16 rounded-xl border border-line object-cover" />
                <button
                  type="button"
                  onClick={() => setImage(null)}
                  aria-label="Bỏ ảnh"
                  className="absolute -right-2 -top-2 flex h-6 w-6 items-center justify-center rounded-full bg-primary text-xs text-white"
                >
                  ×
                </button>
              </span>
            )}
            {imageError && <span className="text-[13px] text-danger">{imageError}</span>}
          </div>
        )}
        <label htmlFor={`ask-${variant}`} className="sr-only">
          Câu hỏi
        </label>
        <textarea
          id={`ask-${variant}`}
          ref={area}
          rows={home ? 2 : 1}
          value={draft}
          maxLength={500}
          onChange={(e) => setDraft(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setTimeout(() => setFocused(false), 150)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder="Hỏi ClickBuy"
          className={`resize-none bg-transparent leading-normal text-ink outline-none placeholder:text-subtle ${home ? "text-base" : "text-[15px]"}`}
        />
        <div className="flex items-center gap-1">
          <LogoMark size={home ? 28 : 26} />
          <span className="flex-1" />
          <div ref={recentBox} className="relative">
            <button
              type="button"
              onClick={() => setRecentOpen((o) => !o)}
              aria-expanded={recentOpen}
              className="inline-flex h-9 items-center gap-1.5 rounded-full px-2.5 text-sm font-medium text-ink hover:bg-soft"
            >
              <HistoryIcon size={home ? 18 : 17} />
              Gần đây
            </button>
            {recentOpen && (
              <div className={`card absolute right-0 z-30 w-80 p-1.5 ${home ? "top-11" : "bottom-11"}`}>
                {conversations.length === 0 ? (
                  <p className="px-3 py-3 text-[13px] text-muted">Chưa có cuộc trò chuyện nào.</p>
                ) : (
                  conversations.slice(0, 8).map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        setRecentOpen(false);
                        router.push(`/c/${c.id}`);
                      }}
                      className="block w-full truncate rounded-xl px-3 py-2 text-left text-[13px] hover:bg-soft2"
                    >
                      {c.title}
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
          <span aria-hidden className="mx-1.5 h-5 w-px bg-line2" />
          <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
          <button
            type="button"
            onClick={() => file.current?.click()}
            disabled={busy}
            aria-label="Thêm ảnh để tìm mẫu tương tự"
            title="Thêm ảnh để tìm mẫu tương tự"
            className="flex h-9 w-9 items-center justify-center rounded-full text-ink hover:bg-soft disabled:opacity-40"
          >
            <PlusIcon size={20} />
          </button>
          {canSend && (
            <button
              type="submit"
              disabled={busy}
              aria-label="Gửi"
              className="ml-1 flex h-8 w-8 items-center justify-center rounded-full bg-primary text-white hover:bg-primary-hover disabled:opacity-40"
            >
              <ArrowUpIcon size={16} />
            </button>
          )}
        </div>
      </form>

      {showSuggestions && (
        <ul aria-label="Thử hỏi" className="flex flex-col gap-0.5 px-2 pt-3">
          {SUGGESTIONS.map((s) => (
            <li key={s}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => send(s)}
                className="flex w-full items-center gap-3.5 rounded-[10px] px-3 py-2.5 text-left text-[15px] text-[#4a4a4a] hover:bg-soft2 hover:text-ink"
              >
                <ArrowRightIcon className="text-subtle" />
                {s}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
