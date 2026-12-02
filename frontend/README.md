# ClickBuy Agent — Frontend

Giao diện web (Next.js 15 + Tailwind) của ClickBuy Agent, chỉ hỗ trợ trình duyệt desktop.

## Chạy khi phát triển

Cần backend FastAPI chạy trước (mặc định `http://localhost:8000`, xem `docs/HANDOFF.md`).

```bash
cp .env.example .env.local   # NEXT_PUBLIC_API_URL trỏ tới backend
npm install
npm run dev                  # http://localhost:3000
```

## Trang

| Đường dẫn | Nội dung |
|---|---|
| `/` | Trang chủ: ô hỏi, danh mục, gợi ý |
| `/new` | Cuộc trò chuyện mới |
| `/c/[id]` | Mở lại cuộc trò chuyện đã lưu |
| `/watchlist` | Theo dõi giá |

## Mã nguồn

- `src/components/`: giao diện (Chat, Composer, ProductCard, ProductDrawer, Watchlist, …)
- `src/lib/`: gọi API và SSE (`api.ts`), trạng thái chat (`chat.tsx`), đăng nhập (`auth.tsx`), số đo (`profile.tsx`)
