import Nav from "@/components/Nav";
import TopBar from "@/components/TopBar";

export default function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh grid-cols-[176px_minmax(0,1fr)] min-[1280px]:grid-cols-[232px_minmax(0,1fr)]">
      <Nav />
      <div className="min-w-0">
        <TopBar />
        {children}
      </div>
    </div>
  );
}
