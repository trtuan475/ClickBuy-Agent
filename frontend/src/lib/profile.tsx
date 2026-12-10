"use client";

// Số đo cá nhân (chiều cao, cân nặng, giới tính, kiểu mặc, vòng ngực/eo/mông) để tư vấn size không phải nhập lại.
// - Đã đăng nhập: số đo lưu theo TÀI KHOẢN (GET/PUT/DELETE /me/profile), không ghi vào trình duyệt -> đăng xuất
//   hoặc người khác đăng nhập trên cùng máy không thấy / không nhận nhầm số đo của bạn.
// - Chưa đăng nhập: lưu tạm trên trình duyệt (localStorage). Lần đăng nhập sau, nếu tài khoản chưa có số đo thì
//   chuyển số đo tạm này vào tài khoản rồi xoá khỏi trình duyệt.
// Số đo đang dùng được gửi kèm mỗi câu hỏi.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import ProfileDialog from "@/components/ProfileDialog";
import { apiFetch, type Profile } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const KEY = "clickbuy.profile";

interface ProfileState {
  profile: Profile | null; // null = chưa lưu
  save: (p: Profile) => Promise<void>;
  clear: () => Promise<void>;
  openEditor: () => void;
}

const Ctx = createContext<ProfileState | null>(null);

export function useProfile(): ProfileState {
  const c = useContext(Ctx);
  if (!c) throw new Error("useProfile phải nằm trong <ProfileProvider>");
  return c;
}

export function hasMeasurements(p: Profile | null): p is Profile & { height_cm: number; weight_kg: number } {
  return !!p?.height_cm && !!p?.weight_kg;
}

export function profileText(p: Profile | null): string {
  if (isEmpty(p)) return "Chưa lưu";
  p = p as Profile;
  const parts = [
    p.height_cm && `${p.height_cm} cm`,
    p.weight_kg && `${p.weight_kg} kg`,
    p.gender && (p.gender === "nam" ? "Nam" : "Nữ"),
    p.fit_pref && `Thích mặc ${p.fit_pref}`,
  ];
  return parts.filter(Boolean).join(" · ");
}

function isEmpty(p: Profile | null | undefined): boolean {
  return !p || !Object.values(p).some((v) => v !== null && v !== undefined && v !== "");
}

function readLocal(): Profile | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "null");
    return v && typeof v === "object" ? v : null;
  } catch {
    return null;
  }
}

function writeLocal(p: Profile | null) {
  try {
    if (p && !isEmpty(p)) localStorage.setItem(KEY, JSON.stringify(p));
    else localStorage.removeItem(KEY);
  } catch {
    /* chế độ ẩn danh */
  }
}

export function ProfileProvider({ children }: { children: React.ReactNode }) {
  const { token, ready } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [open, setOpen] = useState(false);

  // chưa đăng nhập -> số đo tạm trên trình duyệt; đăng nhập -> số đo của tài khoản
  useEffect(() => {
    if (!ready) return;
    if (!token) {
      setProfile(readLocal());
      return;
    }
    let alive = true;
    setProfile(null);
    (async () => {
      try {
        let server = await apiFetch<Profile>("/me/profile", { token });
        const local = readLocal();
        if (isEmpty(server) && !isEmpty(local)) {
          server = await apiFetch<Profile>("/me/profile", { method: "PUT", token, body: local });
        }
        if (!isEmpty(local)) writeLocal(null); // đã thuộc về tài khoản -> không để lại trên máy
        if (alive) setProfile(isEmpty(server) ? null : server);
      } catch {
        /* lỗi mạng: để trống, người dùng nhập lại được */
      }
    })();
    return () => {
      alive = false;
    };
  }, [token, ready]);

  const save = useCallback(
    async (p: Profile) => {
      const clean: Profile = {
        height_cm: p.height_cm || null,
        weight_kg: p.weight_kg || null,
        gender: p.gender || null,
        fit_pref: p.fit_pref || null,
        chest_cm: p.chest_cm || null,
        waist_cm: p.waist_cm || null,
        hip_cm: p.hip_cm || null,
      };
      if (token) await apiFetch("/me/profile", { method: "PUT", token, body: clean });
      else writeLocal(clean);
      setProfile(isEmpty(clean) ? null : clean);
    },
    [token],
  );

  const clear = useCallback(async () => {
    if (token) await apiFetch("/me/profile", { method: "DELETE", token });
    else writeLocal(null);
    setProfile(null);
  }, [token]);

  const openEditor = useCallback(() => setOpen(true), []);
  const value = useMemo(() => ({ profile, save, clear, openEditor }), [profile, save, clear, openEditor]);

  return (
    <Ctx.Provider value={value}>
      {children}
      {open && <ProfileDialog profile={profile} loggedIn={!!token} onSave={save} onClear={clear} onClose={() => setOpen(false)} />}
    </Ctx.Provider>
  );
}
