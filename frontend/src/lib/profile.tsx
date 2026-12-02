"use client";

// Số đo cá nhân (chiều cao, cân nặng, giới tính) để tư vấn size không phải nhập lại.
// - Luôn lưu trên trình duyệt (localStorage) và gửi kèm mỗi câu hỏi.
// - Đã đăng nhập: lưu thêm vào tài khoản (GET/PUT/DELETE /me/profile) để dùng trên máy khác.
//   Lúc đăng nhập: tài khoản đã có số đo -> dùng số đó; chưa có mà trình duyệt có -> đẩy lên tài khoản.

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
  if (!p || (!p.height_cm && !p.weight_kg && !p.gender)) return "Chưa lưu";
  const parts = [p.height_cm && `${p.height_cm} cm`, p.weight_kg && `${p.weight_kg} kg`, p.gender && (p.gender === "nam" ? "Nam" : "Nữ")];
  return parts.filter(Boolean).join(" · ");
}

function isEmpty(p: Profile | null | undefined): boolean {
  return !p || (!p.height_cm && !p.weight_kg && !p.gender);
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
  const { token } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => setProfile(readLocal()), []);

  // đăng nhập -> đồng bộ với tài khoản
  useEffect(() => {
    if (!token) return;
    let alive = true;
    apiFetch<Profile>("/me/profile", { token })
      .then(async (server) => {
        if (!alive) return;
        if (!isEmpty(server)) {
          setProfile(server);
          writeLocal(server);
        } else {
          const local = readLocal();
          if (!isEmpty(local)) await apiFetch("/me/profile", { method: "PUT", token, body: local });
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [token]);

  const save = useCallback(
    async (p: Profile) => {
      const clean: Profile = { height_cm: p.height_cm || null, weight_kg: p.weight_kg || null, gender: p.gender || null };
      if (token) await apiFetch("/me/profile", { method: "PUT", token, body: clean });
      writeLocal(clean);
      setProfile(isEmpty(clean) ? null : clean);
    },
    [token],
  );

  const clear = useCallback(async () => {
    if (token) await apiFetch("/me/profile", { method: "DELETE", token });
    writeLocal(null);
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
