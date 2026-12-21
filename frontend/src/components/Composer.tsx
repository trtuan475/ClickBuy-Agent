"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowRightIcon, ArrowUpIcon, CameraIcon, HistoryIcon, RulerIcon } from "@/components/Icons";
import { resizeImage } from "@/lib/api";
import { useChat } from "@/lib/chat";
import { useProfile } from "@/lib/profile";

export const SUGGESTIONS = [
  "Áo khoác bomber dưới 400k",
  "Váy đen đi tiệc khoảng 400k",
  "Quần jean nữ ống rộng dưới 300k",
  "Giày sneaker trắng đi học",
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
  const { openEditor } = useProfile();
  const [image, setImage] = useState<string | null>(null);
  const [imageError, setImageError] = useState<string | null>(null);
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
  const showSuggestions = home && !recentOpen && !canSend;

  return (
    <div className="group relative w-full">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className={`ask-box card flex flex-wrap items-center gap-2 shadow-stamp ${home ? "!rounded-[22px] p-4" : "!rounded-[22px] px-3 py-2"}`}
      >
        {(image || imageError) && (
          <div className="flex w-full items-center gap-2">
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
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={home ? "Hỏi ClickBuy" : "Hỏi tiếp…"}
          className={`resize-none bg-transparent leading-normal text-ink placeholder:text-subtle focus-visible:outline-none ${home ? "w-full text-lg" : "min-w-0 flex-1 text-sm"}`}
        />
        <div className={`flex items-center gap-2 ${home ? "w-full" : "shrink-0"}`}>
          <input ref={file} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
          <button
            type="button"
            onClick={() => file.current?.click()}
            disabled={busy}
            aria-label="Thêm ảnh để tìm mẫu tương tự"
            title="Thêm ảnh để tìm mẫu tương tự"
            className="btn btn-secondary w-9 !px-0"
          >
            <CameraIcon size={18} />
          </button>
          {home && (
            <button type="button" onClick={openEditor} aria-label="Số đo của bạn" title="Số đo của bạn" className="btn btn-secondary w-9 !px-0">
              <RulerIcon size={18} />
            </button>
          )}
          {home && <span className="flex-1" />}
          {home && (
            <div ref={recentBox} className="relative">
              <button
                type="button"
                onClick={() => setRecentOpen((o) => !o)}
                aria-expanded={recentOpen}
                className="btn btn-secondary"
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
          )}
          {canSend && (
            <button
              type="submit"
              disabled={busy}
              aria-label="Gửi"
              className={`btn btn-primary ${home ? "min-h-10" : "w-9 !px-0"}`}
            >
              {home && "Tìm cho mình"}
              {home ? <ArrowRightIcon size={16} /> : <ArrowUpIcon size={16} />}
            </button>
          )}
        </div>
      </form>

      {showSuggestions && (
        <ul aria-label="Thử hỏi" className="card absolute left-0 right-0 top-full z-20 mt-2 hidden flex-wrap gap-2 p-2 shadow-stamp-sm group-focus-within:flex">
          {SUGGESTIONS.map((s) => (
            <li key={s}>
              <button
                type="button"
                onClick={() => send(s)}
                className="btn btn-secondary"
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
