"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SaleMascot } from "./SaleMascot";

export function AppHeader() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-30 border-b border-pink-100 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-lg items-center justify-between px-4">
        <Link
          href="/"
          aria-current={pathname === "/" ? "page" : undefined}
          className="inline-flex min-h-[44px] items-center gap-2 rounded-xl text-lg font-extrabold tracking-tight text-teal-700"
        >
          <SaleMascot mood="happy" size="xs" />
          <span>SaleAI</span>
        </Link>
        <Link
          href="/profile"
          aria-current={pathname === "/profile" ? "page" : undefined}
          className="inline-flex min-h-[44px] items-center rounded-full bg-teal-50 px-3.5 py-2 text-sm font-semibold text-teal-800 hover:bg-teal-100"
        >
          Hồ sơ số đo
        </Link>
      </div>
    </header>
  );
}
