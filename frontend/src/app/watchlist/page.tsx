import type { Metadata } from "next";
import Watchlist from "@/components/Watchlist";

export const metadata: Metadata = { title: "Theo dõi giá · ClickBuy Agent" };

export default function WatchlistPage() {
  return <Watchlist />;
}
