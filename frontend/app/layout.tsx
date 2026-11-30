import type { Metadata, Viewport } from "next";
import { AppHeader } from "@/components/AppHeader";
import "./globals.css";

export const metadata: Metadata = {
  title: "SaleAI — Mua đúng ngay lần đầu",
  description: "Trợ lý mua sắm bằng giọng nói: kiểm tra size theo bảng size từng shop, tổng tiền cả ship và hạn giao trước khi bạn mua.",
  manifest: "/manifest.json",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#A50064",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" suppressHydrationWarning>
      <body suppressHydrationWarning className="flex min-h-screen flex-col bg-slate-50 text-slate-900 antialiased">
        <AppHeader />
        <main className="mx-auto w-full max-w-lg flex-1 px-4 py-4 sm:py-5">{children}</main>
      </body>
    </html>
  );
}
