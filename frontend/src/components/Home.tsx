"use client";

import Link from "next/link";
import Composer from "@/components/Composer";
import { Thumb } from "@/components/ProductCard";
import { CameraIcon } from "@/components/Icons";
import { useAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { profileText, useProfile } from "@/lib/profile";

// Ảnh sản phẩm dùng để minh hoạ danh mục và gợi ý tìm kiếm.
const CATEGORIES = [
  { label: "Áo khoác", image: "https://p16-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/7810a56525304c46ad28ec2871e72755~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my3&from=604555543" },
  { label: "Áo thun", image: "https://p16-oec-va.ibyteimg.com/tos-maliva-i-o3syd03w52-us/17f25476fd694a64bd4f2e53308f16a1~tplv-o3syd03w52-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my&from=604555543" },
  { label: "Váy đầm", image: "https://p19-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/13867103f7b14571886eee5275024ca4~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my&from=604555543" },
  { label: "Quần jean", image: "https://p16-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/10a86bb21b7f417e876576d04a110924~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my3&from=604555543" },
  { label: "Túi xách", image: "https://p16-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/69a387234e584784bf9f6f22593cf3fb~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my&from=604555543" },
  { label: "Giày", image: "https://p16-oec-va.ibyteimg.com/tos-maliva-i-o3syd03w52-us/8d45bd46f9454730bf0f641ee6046fd1~tplv-o3syd03w52-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my2&from=604555543" },
];

const BOMBER_QUERY = "Áo khoác bomber dưới 400k";
const FEATURED = [
  { name: "Áo khoác bomber dù hai lớp trượt nước cản gió chống tia UV menwear jacket", image_url: "https://p16-oec-va.ibyteimg.com/tos-maliva-i-o3syd03w52-us/f90d592927b94952bd0bd30bfe4cc000~tplv-o3syd03w52-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my&from=604555543" },
  { name: "Áo Khoác bomber trần bông ba lớp trơn basic 5 màu JULIDO dạ ép mùa đông", image_url: "https://p16-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/731e0c6c7d944030a5b066c282887fd7~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my&from=604555543" },
  { name: "[ DEAL MẪU MỚI ] Áo Khoác Bomber - Áo Khoác Nữ Dạ Ép Dáng Ngắn Croptop Nữ Thu Đông Mặc Tết 2027", image_url: "https://p16-oec-sg.ibyteimg.com/tos-alisg-i-aphluv4xwc-sg/d686be9ba6284ec6a2fa59e6861b28a3~tplv-aphluv4xwc-resize-jpeg:800:800.jpeg?dr=15584&t=555f072d&ps=933b5bde&shp=2408c917&shcp=78ae5c14&idc=my2&from=604555543" },
];
const POSITIONS = [
  "left-0 top-14 -rotate-6",
  "right-0 top-4 z-10 rotate-[4deg]",
  "left-[24%] top-[225px] z-20 -rotate-2",
];
const FEATURED_LABELS = ["Bomber dù", "Bomber chần bông", "Bomber dáng ngắn"];

export default function Home() {
  const { send, requestImage, busy } = useChat();
  const { profile, openEditor } = useProfile();
  const { email, requireLogin } = useAuth();

  return (
    <main className="mx-auto max-w-[1400px] px-6 pb-16 min-[1280px]:px-12 pt-11">
      <section className="grid grid-cols-[minmax(0,1.2fr)_minmax(0,.8fr)] items-center gap-5 min-[1280px]:gap-10">
        <div>
          <h1 className="font-display text-[clamp(48px,4.6vw,76px)] font-black leading-[1.15] tracking-[-0.035em]">
            <span className="min-[1280px]:whitespace-nowrap">Muốn mặc gì?</span>
            <br />
            <span className="min-[1280px]:whitespace-nowrap">
              <mark className="rounded-[.1em] bg-yellow px-[.09em] text-ink">Cứ hỏi</mark>{" "}
              <span className="text-primary">ClickBuy.</span>
            </span>
          </h1>
          <p className="mb-6 mt-4 max-w-[560px] text-lg leading-relaxed text-muted">
            Tả món đồ bằng lời hoặc gửi một tấm ảnh. ClickBuy tìm trên TikTok Shop, so giá giúp bạn và gợi ý size theo số đo của bạn.
          </p>
          <Composer variant="home" />
        </div>

        <div className="relative h-[466px]" aria-label="Gợi ý tìm áo khoác bomber">
          {FEATURED.map((p, i) => (
            <figure key={p.image_url} className={`card absolute w-[55%] max-w-[248px] p-2 shadow-stamp ${POSITIONS[i]}`}>
              <Thumb p={p} className="aspect-square w-full rounded-lg border-2 border-ink" />
              <figcaption className="px-1 pt-2 text-xs font-semibold">{FEATURED_LABELS[i]}</figcaption>
            </figure>
          ))}
          <button
            type="button"
            onClick={() => send(BOMBER_QUERY)}
            disabled={busy}
            className="absolute -right-1 -top-2 z-[21] max-w-44 rotate-[5deg] rounded-[14px] border-2 border-ink bg-primary px-3.5 py-2.5 text-left font-display text-base font-extrabold leading-snug text-white shadow-stamp hover:rotate-0 disabled:opacity-60"
          >
            Khám phá áo khoác bomber ↗
          </button>
        </div>
      </section>

      <h2 className="mb-4 mt-12 font-display text-[32px] font-extrabold tracking-tight">Khám phá theo danh mục</h2>
      <div className="grid grid-cols-3 gap-4 min-[1280px]:grid-cols-6">
        {CATEGORIES.map((c) => (
          <button
            key={c.label}
            onClick={() => send(`${c.label} bán chạy`)}
            disabled={busy}
            className="card lift-card relative overflow-hidden text-left"
          >
            <Thumb p={{ image_url: c.image, name: c.label }} className="aspect-square w-full border-b-2 border-ink" />
            <span className="block px-3 py-2.5 font-display text-lg font-extrabold">{c.label}</span>
          </button>
        ))}
      </div>

      <h2 className="mb-4 mt-12 font-display text-[32px] font-extrabold tracking-tight">Cách khác để bắt đầu</h2>
      <div className="grid grid-cols-[1.25fr_1fr_1fr] gap-4">
        <Way className="!bg-yellow" title="Tìm bằng hình ảnh" text="Gửi ảnh một món đồ, ClickBuy tìm mẫu tương tự đang bán trên TikTok Shop.">
          <button onClick={requestImage} disabled={busy} className="btn btn-ink min-h-9 px-4 text-sm">
            <CameraIcon size={16} strokeWidth={2} />
            Tải ảnh lên
          </button>
        </Way>
        <Way
          className="!bg-primary text-white"
          title="Tư vấn chọn size"
          text={
            profile
              ? `Số đo đã lưu: ${profileText(profile)}. Tìm mẫu rồi hỏi “mặc size gì” là ClickBuy gợi ý ngay.`
              : "Lưu chiều cao, cân nặng một lần; ClickBuy gợi ý size theo form của từng mẫu, không phải nhập lại."
          }
        >
          <button onClick={openEditor} className="btn btn-secondary min-h-9 px-4 text-sm text-ink">
            {profile ? "Sửa số đo" : "Nhập số đo"}
          </button>
        </Way>
        <Way title="Theo dõi giá" text="Lưu sản phẩm và đặt mức giá mong muốn, nhận email khi giá giảm.">
          {email ? (
            <Link href="/watchlist" className="btn btn-secondary min-h-9 px-4 text-sm text-ink">
              Xem danh sách theo dõi
            </Link>
          ) : (
            <button onClick={() => requireLogin()} className="btn btn-secondary min-h-9 px-4 text-sm text-ink">
              Đăng nhập để theo dõi
            </button>
          )}
        </Way>
      </div>
    </main>
  );
}

function Way({ title, text, className = "", children }: { title: string; text: string; className?: string; children: React.ReactNode }) {
  return (
    <section className={`card flex flex-col gap-2 p-5 ${className}`}>
      <h3 className="font-display text-2xl font-extrabold leading-snug">{title}</h3>
      <p className="text-sm leading-relaxed">{text}</p>
      <div className="mt-auto pt-2">{children}</div>
    </section>
  );
}
