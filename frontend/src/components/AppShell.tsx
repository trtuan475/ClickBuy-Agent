import Nav from "@/components/Nav";
import TopBar from "@/components/TopBar";

/** Khung trang: thanh trên tối màu + menu trái + nội dung. */
export default function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh min-w-[1024px] flex-col">
      <TopBar />
      <div className="flex flex-1">
        <Nav />
        <div className="min-w-0 flex-1">{children}</div>
      </div>
    </div>
  );
}
