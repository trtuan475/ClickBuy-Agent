import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import AppShell from "@/components/AppShell";
import { AuthProvider } from "@/lib/auth";
import { ChatProvider } from "@/lib/chat";
import { ProfileProvider } from "@/lib/profile";

const font = Inter({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-sans",
});

export const metadata: Metadata = {
  title: "ClickBuy Agent",
  description: "Trợ lý AI tìm sản phẩm thời trang trên TikTok Shop, kèm giá và link mua thật.",
  icons: { icon: "/favicon.png" },
};

// Chỉ hỗ trợ trình duyệt desktop
export const viewport: Viewport = { width: 1280 };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="vi">
      <body className={`${font.variable} font-sans antialiased`}>
        <AuthProvider>
          <ProfileProvider>
            <ChatProvider>
              <AppShell>{children}</AppShell>
            </ChatProvider>
          </ProfileProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
