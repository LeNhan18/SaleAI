"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { getHealth, IS_MOCK_MODE, isAbortError } from "@/lib/api";
import { SaleMascot } from "./SaleMascot";
import { useAccount } from "./AccountProvider";

type ConnectionBadge =
  | { label: string; title: string; dotClass: string; pillClass: string }
  | null;

const MOCK_BADGE: NonNullable<ConnectionBadge> = {
  label: "Chế độ thử",
  title: "Đang chạy dữ liệu mô phỏng trên trình duyệt",
  dotClass: "bg-amber-500",
  pillClass: "border-amber-200 bg-amber-50 text-amber-800",
};

export function AppHeader() {
  const account = useAccount();
  const pathname = usePathname();
  const [liveBadge, setLiveBadge] = useState<ConnectionBadge>(null);

  useEffect(() => {
    if (IS_MOCK_MODE) return;
    const controller = new AbortController();
    getHealth(controller.signal)
      .then((health) => {
        if (health.ai_mode === "mock") {
          setLiveBadge({
            label: "API thử",
            title: "Đã kết nối máy chủ (AI chế độ thử)",
            dotClass: "bg-amber-500",
            pillClass: "border-amber-200 bg-amber-50 text-amber-800",
          });
        } else {
          setLiveBadge({
            label: "Trực tuyến",
            title: "Đã kết nối máy chủ trực tuyến",
            dotClass: "bg-emerald-500",
            pillClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
          });
        }
      })
      .catch((err: unknown) => {
        if (isAbortError(err)) return;
        setLiveBadge({
          label: "Mất kết nối",
          title: "Chưa kết nối được máy chủ",
          dotClass: "bg-rose-500",
          pillClass: "border-rose-200 bg-rose-50 text-rose-800",
        });
      });
    return () => controller.abort();
  }, []);

  const badge: ConnectionBadge = IS_MOCK_MODE ? MOCK_BADGE : liveBadge;

  const isOutfit = pathname === "/outfit";
  const isProfile = pathname === "/profile";

  return (
    <header className="sticky top-0 z-30 border-b border-pink-100 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex min-h-14 max-w-lg flex-wrap items-center justify-between gap-1.5 px-3 py-1 sm:gap-2 sm:px-4">
        <div className="flex min-w-0 items-center gap-1.5 sm:gap-2">
          <Link
            href="/"
            aria-current={pathname === "/" ? "page" : undefined}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-xl text-base font-extrabold tracking-tight text-teal-700 sm:gap-2 sm:text-lg"
          >
            <SaleMascot mood="happy" size="xs" />
            <span>SaleAI</span>
          </Link>
          {badge ? (
            <span
              role="status"
              title={badge.title}
              className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-1.5 py-0.5 text-[10px] font-semibold leading-4 whitespace-nowrap sm:px-2 sm:text-[11px] ${badge.pillClass}`}
            >
              <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${badge.dotClass}`} />
              <span>{badge.label}</span>
            </span>
          ) : null}
        </div>
        <nav aria-label="Điều hướng chính" className="flex shrink-0 items-center gap-1.5">
          <Link
            href="/outfit"
            aria-current={isOutfit ? "page" : undefined}
            className={`inline-flex min-h-[44px] shrink-0 items-center whitespace-nowrap rounded-full px-3 py-2 text-xs font-semibold transition sm:px-3.5 sm:text-sm ${
              isOutfit
                ? "bg-teal-700 text-white shadow-sm"
                : "bg-teal-50 text-teal-800 hover:bg-teal-100"
            }`}
          >
            Phối bộ
          </Link>
          <Link
            href="/profile"
            aria-current={isProfile ? "page" : undefined}
            className={`inline-flex min-h-[44px] shrink-0 items-center whitespace-nowrap rounded-full px-3 py-2 text-xs font-semibold transition sm:px-3.5 sm:text-sm ${
              isProfile
                ? "bg-teal-700 text-white shadow-sm"
                : "bg-teal-50 text-teal-800 hover:bg-teal-100"
            }`}
          >
            Hồ sơ
          </Link>
          <Link href="/account" aria-current={pathname === "/account" ? "page" : undefined}
            className="inline-flex min-h-[44px] max-w-[112px] items-center rounded-full bg-pink-50 px-3 text-xs font-semibold text-pink-900 sm:text-sm">
            <span className="truncate">{account.user?.username ?? "Tài khoản"}</span>
          </Link>
          {account.user ? <button type="button" onClick={() => void account.logout().catch(() => {})}
            className="inline-flex min-h-[44px] items-center rounded-full px-2 text-xs font-semibold text-slate-700">Đăng xuất</button> : null}
        </nav>
      </div>
    </header>
  );
}
