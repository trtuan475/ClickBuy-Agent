"use client";

import { useEffect, useRef, useState } from "react";
import { CloseIcon, TrashIcon } from "@/components/Icons";
import type { Profile } from "@/lib/api";

/** Hộp thoại nhập số đo cá nhân (chiều cao, cân nặng, giới tính, kiểu mặc ưa thích, vòng ngực/eo/mông). */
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
  const [fit, setFit] = useState<"ôm" | "vừa" | "rộng" | "">(profile?.fit_pref ?? "");
  const [chest, setChest] = useState(profile?.chest_cm ? String(profile.chest_cm) : "");
  const [waist, setWaist] = useState(profile?.waist_cm ? String(profile.waist_cm) : "");
  const [hip, setHip] = useState(profile?.hip_cm ? String(profile.hip_cm) : "");
  const [tab, setTab] = useState<"info" | "body">("info");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const first = useRef<HTMLInputElement>(null);

  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const panel = dialog.current;
    const trigger = document.activeElement;
    panel?.showModal();
    first.current?.focus();
    return () => {
      panel?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus();
    };
  }, []);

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
    const num = (v: string) => (v.trim() ? Number(v) : null);
    const c = num(chest), wa = num(waist), hi = num(hip);
    if ([c, wa, hi].some((v, i) => v !== null && !(v >= [50, 40, 50][i] && v <= [160, 160, 170][i]))) setTab("body");
    if (c !== null && !(c >= 50 && c <= 160)) return setError("Vòng ngực phải từ 50 đến 160 cm.");
    if (wa !== null && !(wa >= 40 && wa <= 160)) return setError("Vòng eo phải từ 40 đến 160 cm.");
    if (hi !== null && !(hi >= 50 && hi <= 170)) return setError("Vòng mông phải từ 50 đến 170 cm.");
    run(() => onSave({ height_cm: h, weight_kg: w, gender: gender || null, fit_pref: fit || null, chest_cm: c, waist_cm: wa, hip_cm: hi }));
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="profile-title"
      className="card m-auto max-h-[calc(100dvh-2rem)] w-[440px] max-w-[calc(100%-2rem)] overflow-y-auto text-ink shadow-stamp backdrop:bg-[rgba(26,18,16,0.35)]"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const controls = [...event.currentTarget.querySelectorAll<HTMLElement>("button, input, select, textarea, a[href]")]
          .filter((el) => el.tabIndex >= 0 && !el.matches(":disabled") && el.getClientRects().length > 0);
        const edge = event.shiftKey ? controls[0] : controls[controls.length - 1];
        if (document.activeElement === edge) {
          event.preventDefault();
          (event.shiftKey ? controls[controls.length - 1] : controls[0])?.focus();
        }
      }}
    >
        <div className="flex items-center rounded-t-[14px] border-b-2 border-ink bg-yellow px-6 py-4">
          <h2 id="profile-title" className="flex-1 font-display text-xl font-extrabold">
            Thông tin của bạn
          </h2>
          <button onClick={onClose} aria-label="Đóng" className="-mr-2 flex h-9 w-9 items-center justify-center rounded-lg text-muted hover:bg-soft hover:text-ink">
            <CloseIcon />
          </button>
        </div>
        <div role="tablist" className="flex border-b border-line">
          {(
            [
              ["info", "Thông tin"],
              ["body", "Số đo"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={tab === k}
              onClick={() => setTab(k)}
              className={`-mb-px flex-1 border-b-2 py-3.5 text-[15px] ${tab === k ? "border-ink font-semibold" : "border-transparent text-muted hover:text-ink"}`}
            >
              {label}
            </button>
          ))}
        </div>

        <form onSubmit={submit} className="flex flex-col gap-5 px-6 py-5">
          {tab === "info" ? (
            <>
              <label className="flex flex-col gap-1.5 text-[13px] font-medium">
                Giới tính
                <span className="relative">
                  <select
                    value={gender}
                    onChange={(e) => setGender(e.target.value as "nam" | "nữ" | "")}
                    className="field h-12 w-full appearance-none bg-white pr-10 text-[15px]"
                  >
                    <option value="">Không chọn</option>
                    <option value="nữ">Nữ</option>
                    <option value="nam">Nam</option>
                  </select>
                  <svg aria-hidden viewBox="0 0 24 24" className="pointer-events-none absolute right-4 top-1/2 h-4 w-4 -translate-y-1/2" fill="currentColor">
                    <path d="M6 9h12l-6 7z" />
                  </svg>
                </span>
              </label>
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1.5 text-[13px] font-medium">
                  Chiều cao (cm)
                  <input ref={first} type="number" inputMode="numeric" min={100} max={220} value={height} onChange={(e) => setHeight(e.target.value)} className="field h-12 text-[15px]" />
                </label>
                <label className="flex flex-col gap-1.5 text-[13px] font-medium">
                  Cân nặng (kg)
                  <input type="number" inputMode="numeric" min={20} max={200} value={weight} onChange={(e) => setWeight(e.target.value)} className="field h-12 text-[15px]" />
                </label>
              </div>
              <fieldset>
                <legend className="mb-3 text-[13px] font-medium">Sở thích về độ vừa vặn</legend>
                <div className="relative grid grid-cols-3">
                  <span aria-hidden className="absolute left-[16.67%] right-[16.67%] top-[11px] h-0.5 bg-line2" />
                  {(
                    [
                      ["ôm", "Ôm sát"],
                      ["vừa", "Tiêu chuẩn"],
                      ["rộng", "Rộng"],
                    ] as const
                  ).map(([v, label]) => (
                    <label key={v} className="relative flex cursor-pointer flex-col items-center gap-2 text-[13px]">
                      <input type="radio" name="fit" value={v} checked={fit === v} onChange={() => setFit(v)} className="peer sr-only" />
                      <span
                        className={`flex h-6 w-6 items-center justify-center rounded-full border-2 bg-white peer-focus-visible:ring-2 peer-focus-visible:ring-primary ${
                          fit === v ? "border-ink" : "border-line2"
                        }`}
                      >
                        {fit === v && <span className="h-3 w-3 rounded-full bg-ink" />}
                      </span>
                      <span className={fit === v ? "font-semibold" : "text-muted"}>{label}</span>
                    </label>
                  ))}
                </div>
                {fit && (
                  <button type="button" onClick={() => setFit("")} className="mt-2 text-xs text-muted hover:underline">
                    Bỏ chọn
                  </button>
                )}
              </fieldset>
            </>
          ) : (
            <>
              {(
                [
                  ["Vòng ngực (cm)", "Đo vòng quanh chỗ đầy nhất của ngực", chest, setChest],
                  ["Vòng eo (cm)", "Đo vòng quanh chỗ nhỏ nhất của eo", waist, setWaist],
                  ["Vòng mông (cm)", "Đo vòng quanh chỗ đầy nhất của mông", hip, setHip],
                ] as const
              ).map(([label, hint, v, set]) => (
                <label key={label} className="flex flex-col gap-1.5 text-[13px] font-medium">
                  {label}
                  <input type="number" inputMode="numeric" value={v} onChange={(e) => set(e.target.value)} className="field h-12 text-[15px]" />
                  <span className="text-xs font-normal text-muted">{hint}</span>
                </label>
              ))}
            </>
          )}

          {error && (
            <p role="alert" className="rounded-xl bg-[#fdecea] px-3 py-2 text-[13px] text-danger">
              {error}
            </p>
          )}
          <p className="text-xs leading-relaxed text-muted">{loggedIn ? "Số đo được lưu vào tài khoản của bạn." : "Số đo chỉ lưu trên trình duyệt này."}</p>
          <div className="flex items-center gap-2">
            <button type="submit" disabled={busy} className="btn btn-primary min-h-10 px-5 text-sm">
              {busy ? "Đang lưu…" : "Lưu"}
            </button>
            <button type="button" onClick={onClose} className="btn btn-secondary min-h-10">
              Huỷ
            </button>
          </div>
          {profile && (
            <button type="button" disabled={busy} onClick={() => {
              if (window.confirm("Xoá số đo đã lưu? Bạn sẽ cần nhập lại số đo để được tư vấn size.")) void run(onClear);
            }} className="flex items-center gap-2 self-start text-[13px] underline hover:text-danger">
              <TrashIcon size={16} />
              Xoá số đo đã lưu
            </button>
          )}
        </form>
    </dialog>
  );
}
