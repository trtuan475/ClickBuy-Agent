"use client";

import { useEffect, useRef, useState } from "react";
import { CloseIcon, RulerIcon } from "@/components/Icons";
import type { Profile } from "@/lib/api";

/** Hộp thoại nhập số đo cá nhân (chiều cao, cân nặng, giới tính). */
export default function ProfileDialog({
  profile,
  loggedIn,
  onSave,
  onClear,
  onClose,
}: {
  profile: Profile | null;
  loggedIn: boolean;
  onSave: (p: Profile) => Promise<void>;
  onClear: () => Promise<void>;
  onClose: () => void;
}) {
  const [height, setHeight] = useState(profile?.height_cm ? String(profile.height_cm) : "");
  const [weight, setWeight] = useState(profile?.weight_kg ? String(profile.weight_kg) : "");
  const [gender, setGender] = useState<"nam" | "nữ" | "">(profile?.gender ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const first = useRef<HTMLInputElement>(null);

  useEffect(() => {
    first.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không lưu được");
      setBusy(false);
    }
  }

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const h = height.trim() ? Number(height) : null;
    const w = weight.trim() ? Number(weight) : null;
    if (h !== null && !(h >= 100 && h <= 220)) return setError("Chiều cao phải từ 100 đến 220 cm.");
    if (w !== null && !(w >= 20 && w <= 200)) return setError("Cân nặng phải từ 20 đến 200 kg.");
    run(() => onSave({ height_cm: h, weight_kg: w, gender: gender || null }));
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-[rgba(26,26,26,0.35)] px-4" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="profile-title"
        className="flex w-[440px] flex-col gap-5 rounded-3xl bg-white p-8"
        style={{ boxShadow: "0 0 0 1px var(--line2), 0 6px 20px rgba(0,0,0,0.07)" }}
      >
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-soft">
            <RulerIcon />
          </span>
          <h2 id="profile-title" className="flex-1 text-xl font-semibold">
            Số đo của bạn
          </h2>
          <button onClick={onClose} aria-label="Đóng" className="-mr-2 flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-soft hover:text-ink">
            <CloseIcon />
          </button>
        </div>
        <p className="-mt-2 text-sm leading-relaxed text-muted">
          ClickBuy dùng số đo này để gợi ý size, bạn không phải nhập lại mỗi lần hỏi.{" "}
          {loggedIn ? "Số đo được lưu vào tài khoản của bạn." : "Số đo chỉ lưu trên trình duyệt này."}
        </p>

        <form onSubmit={submit} className="flex flex-col gap-4">
          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1.5 text-[13px] font-medium">
              Chiều cao (cm)
              <input ref={first} type="number" inputMode="numeric" min={100} max={220} placeholder="vd 170" value={height} onChange={(e) => setHeight(e.target.value)} className="field h-11" />
            </label>
            <label className="flex flex-col gap-1.5 text-[13px] font-medium">
              Cân nặng (kg)
              <input type="number" inputMode="numeric" min={20} max={200} placeholder="vd 60" value={weight} onChange={(e) => setWeight(e.target.value)} className="field h-11" />
            </label>
          </div>
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-[13px] font-medium">Thường mặc đồ</legend>
            <div className="flex gap-2">
              {(["nam", "nữ", ""] as const).map((g) => (
                <label
                  key={g || "none"}
                  className={`flex min-h-10 flex-1 cursor-pointer items-center justify-center rounded-full text-[13px] font-semibold ${
                    gender === g ? "bg-primary text-white" : "bg-white text-ink shadow-[inset_0_0_0_1px_var(--line2)] hover:bg-soft2"
                  }`}
                >
                  <input type="radio" name="gender" value={g} checked={gender === g} onChange={() => setGender(g)} className="sr-only" />
                  {g === "nam" ? "Nam" : g === "nữ" ? "Nữ" : "Không chọn"}
                </label>
              ))}
            </div>
          </fieldset>
          {error && (
            <p role="alert" className="rounded-xl bg-[#fdecea] px-3 py-2 text-[13px] text-danger">
              {error}
            </p>
          )}
          <div className="mt-1 flex items-center gap-2">
            <button type="submit" disabled={busy} className="btn btn-primary min-h-10 px-5 text-sm">
              {busy ? "Đang lưu…" : "Lưu số đo"}
            </button>
            <button type="button" onClick={onClose} className="btn btn-secondary min-h-10">
              Huỷ
            </button>
            <span className="flex-1" />
            {profile && (
              <button type="button" disabled={busy} onClick={() => run(onClear)} className="btn px-1.5 text-[#8e1f0b] hover:underline">
                Xoá số đo
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
