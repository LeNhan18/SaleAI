import type { Metadata, Viewport } from "next";
import { AppHeader } from "@/components/AppHeader";
import { AccountProvider } from "@/components/AccountProvider";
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
        <a
          href="#main-content"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-2 focus:z-50 focus:inline-flex focus:min-h-[44px] focus:items-center focus:rounded-xl focus:bg-teal-700 focus:px-4 focus:text-sm focus:font-bold focus:text-white focus:shadow-md focus:outline focus:outline-2 focus:outline-offset-2 focus:outline-teal-900"
        >
          Chuyển đến nội dung chính
        </a>
        <AccountProvider>
        <AppHeader />
        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-lg flex-1 px-4 py-4 outline-none sm:py-5"
        >
          {children}
        </main>
        </AccountProvider>
      </body>
    </html>
  );
}
