"use client";

import Link from "next/link";
import Composer from "@/components/Composer";
import { CameraIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { profileText, useProfile } from "@/lib/profile";

// Hình nét minh hoạ danh mục (các danh mục có nhiều sản phẩm nhất trong dữ liệu hiện tại)
const CATEGORIES: { label: string; query: string; bg: string; paths: [string, string, string] }[] = [
  {
    label: "Áo khoác",
    query: "áo khoác bán chạy",
    bg: "#EDEBE6",
    paths: [
      "M46 28 L36 32 L26 44 L20 94 L30 96 L36 58 L37 100 L83 100 L84 58 L90 96 L100 94 L94 44 L84 32 L74 28 Q67 36 60 36 Q53 36 46 28 Z",
      "M46 28 Q46 14 60 14 Q74 14 74 28 M43 78 H52 M68 78 H77 M21 88 L31 90 M89 90 L99 88",
      "M60 36 V100",
    ],
  },
  {
    label: "Áo thun",
    query: "áo thun bán chạy",
    bg: "#E9ECEF",
    paths: ["M42 30 L52 26 Q60 34 68 26 L78 30 L96 46 L86 58 L78 52 L78 96 L42 96 L42 52 L34 58 L24 46 Z", "M52 26 Q60 38 68 26", "M50 70 H70"],
  },
  {
    label: "Váy đầm",
    query: "váy đầm bán chạy",
    bg: "#EEEAE8",
    paths: ["M48 30 H72 L74 46 Q60 52 46 46 Z", "M46 46 Q60 52 74 46 L92 98 Q60 106 28 98 Z", "M50 20 V30 M70 20 V30"],
  },
  {
    label: "Quần jean",
    query: "quần jean bán chạy",
    bg: "#E6EAEE",
    paths: ["M38 20 H82 L88 102 H67 L60 54 L53 102 H32 Z", "M44 30 Q46 42 54 40 M76 30 Q74 42 66 40", "M38 30 H82"],
  },
  {
    label: "Túi xách",
    query: "túi xách bán chạy",
    bg: "#ECEBEF",
    paths: ["M30 46 H90 L96 98 H24 Z", "M46 46 Q46 26 60 26 Q74 26 74 46", "M30 60 H90"],
  },
  {
    label: "Giày",
    query: "giày bán chạy",
    bg: "#F1F1F1",
    paths: [
      "M18 80 Q20 58 34 54 L50 52 Q58 64 78 66 L98 72 Q104 76 102 86 L18 86 Z",
      "M16 86 H104 V92 Q60 97 16 92 Z",
      "M52 58 L58 54 M58 62 L64 58 M64 65 L70 61",
    ],
  },
];
const TILTS = [-2.5, 1.5, -1, 2, -1.5, 1.5];
const OFFSETS = [0, -4, 6, -2, 4, 0];

export default function Home() {
  const { send, requestImage, busy } = useChat();
  const { profile, openEditor } = useProfile();
  const { email, requireLogin } = useAuth();

  return (
    <main className="px-10 pb-14 pt-[72px]">
      <div className="mx-auto flex max-w-[1000px] flex-col">
        <h1 className="text-center text-[40px] font-semibold leading-tight tracking-[-0.025em]">
          Chào mừng đến ClickBuy
          <br />
          Hôm nay bạn muốn tìm gì?
        </h1>

        <div className="mx-auto mt-9 w-full max-w-[720px]">
          <Composer variant="home" />
        </div>

        <h2 className="mb-5 mt-16 text-[19px] font-semibold">Khám phá theo danh mục</h2>
        <div className="grid grid-cols-6">
          {CATEGORIES.map((c, i) => (
            <button
              key={c.label}
              onClick={() => send(c.query)}
              disabled={busy}
              className="relative -mx-1 flex flex-col gap-3 rounded-[18px] bg-white p-2 pb-4 text-left transition duration-200 hover:!z-10 hover:![transform:rotate(0deg)_translateY(-6px)] hover:!shadow-[0_14px_32px_rgba(0,0,0,0.14)]"
              style={{
                transform: `rotate(${TILTS[i]}deg) translateY(${OFFSETS[i]}px)`,
                zIndex: i % 2 ? 2 : 1,
                boxShadow: "0 1px 2px rgba(0,0,0,.06), 0 10px 28px rgba(0,0,0,.08)",
              }}
            >
              <div className="flex aspect-[1/1.08] items-center justify-center rounded-xl" style={{ background: c.bg }}>
                <svg aria-hidden="true" width="78%" viewBox="0 0 120 120" fill="none" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="60" cy="62" r="44" fill="#FFFFFF" opacity="0.7" />
                  <path d={c.paths[0]} stroke="#303030" strokeWidth="2.5" fill="#FFFFFF" />
                  <path d={c.paths[1]} stroke="#303030" strokeWidth="2.5" fill="none" />
                  <path d={c.paths[2]} stroke="#A1A1A1" strokeWidth="2.5" />
                </svg>
              </div>
              <span className="px-2.5 text-sm font-medium">{c.label}</span>
            </button>
          ))}
        </div>

        <h2 className="mb-5 mt-14 text-[19px] font-semibold">Cách khác để bắt đầu</h2>
        <div className="grid grid-cols-3 gap-5">
          <Way title="Tìm bằng hình ảnh" text="Gửi ảnh một món đồ, ClickBuy tìm mẫu tương tự đang bán trên TikTok Shop.">
            <button onClick={requestImage} disabled={busy} className="btn btn-primary min-h-9 px-4 text-sm">
              <CameraIcon size={16} strokeWidth={2} />
              Tải ảnh lên
            </button>
          </Way>
          <Way
            title="Tư vấn chọn size"
            text={
              profile
                ? `Số đo đã lưu: ${profileText(profile)}. Tìm mẫu rồi hỏi “mặc size gì” là ClickBuy gợi ý ngay.`
                : "Lưu chiều cao, cân nặng một lần; ClickBuy gợi ý size theo form của từng mẫu, không phải nhập lại."
            }
          >
            <button onClick={openEditor} className="btn btn-primary min-h-9 px-4 text-sm">
              {profile ? "Sửa số đo" : "Nhập số đo"}
            </button>
          </Way>
          <Way title="Theo dõi giá" text="Lưu sản phẩm và đặt mức giá mong muốn, nhận email khi giá giảm.">
            {email ? (
              <Link href="/watchlist" className="btn btn-primary min-h-9 px-4 text-sm">
                Xem danh sách theo dõi
              </Link>
            ) : (
              <button onClick={() => requireLogin()} className="btn btn-primary min-h-9 px-4 text-sm">
                Đăng nhập để theo dõi
              </button>
            )}
          </Way>
        </div>
      </div>
    </main>
  );
}

function Way({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5 rounded-[18px] bg-white p-[22px] pb-5" style={{ boxShadow: "0 1px 2px rgba(0,0,0,.05), inset 0 0 0 1px var(--line)" }}>
      <span className="text-[17px] font-semibold">{title}</span>
      <span className="text-sm leading-relaxed text-muted">{text}</span>
      <div className="mt-3.5">{children}</div>
    </div>
  );
}
