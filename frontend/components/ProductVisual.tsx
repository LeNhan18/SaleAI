"use client";

import { useState } from "react";
import Image from "next/image";
import type { Category, Color, Offer } from "@/lib/api";

export type ProductVisualProps = {
  offer: Offer;
  recommendedSize?: string | null;
  compact?: boolean;
};

type GarmentPalette = {
  fill: string;
  shade: string;
  stroke: string;
  detail: string;
};

const COLOR_PALETTES: Record<Color, GarmentPalette> = {
  trang: { fill: "#FFFFFF", shade: "#F1F5F9", stroke: "#CBD5E1", detail: "#94A3B8" },
  xanh_nhat: { fill: "#DBEAFE", shade: "#BFDBFE", stroke: "#93C5FD", detail: "#60A5FA" },
  xanh_navy: { fill: "#1E3A5F", shade: "#172554", stroke: "#1E40AF", detail: "#93C5FD" },
  den: { fill: "#1E293B", shade: "#0F172A", stroke: "#334155", detail: "#64748B" },
  xam: { fill: "#CBD5E1", shade: "#94A3B8", stroke: "#64748B", detail: "#475569" },
  be: { fill: "#F5EBDD", shade: "#E6D5BC", stroke: "#C9B393", detail: "#A88E6B" },
  hong: { fill: "#FFE0EF", shade: "#FFC2DF", stroke: "#F45CA5", detail: "#D82D8B" },
  khac: { fill: "#E2E8F0", shade: "#CBD5E1", stroke: "#94A3B8", detail: "#64748B" },
};

function GarmentSvg({ category, color }: { category: Category; color: Color | null }) {
  const palette = COLOR_PALETTES[color ?? "khac"];

  if (category === "quan_tay" || category === "quan_jean") {
    return (
      <svg viewBox="0 0 120 120" fill="none" className="h-full w-full drop-shadow-sm">
        <path
          d="M36 16H84L88 106H65L60 52L55 106H32L36 16Z"
          fill={palette.fill}
          stroke={palette.stroke}
          strokeWidth="2.5"
          strokeLinejoin="round"
        />
        <path d="M36 25H84" stroke={palette.detail} strokeWidth="2" />
        <path d="M60 16V48" stroke={palette.detail} strokeWidth="1.8" strokeDasharray="3 3" />
      </svg>
    );
  }

  if (category === "vay") {
    return (
      <svg viewBox="0 0 120 120" fill="none" className="h-full w-full drop-shadow-sm">
        <path
          d="M44 18L60 28L76 18L84 36L74 50L92 104H28L46 50L36 36L44 18Z"
          fill={palette.fill}
          stroke={palette.stroke}
          strokeWidth="2.5"
          strokeLinejoin="round"
        />
        <path d="M46 50H74" stroke={palette.detail} strokeWidth="2" />
      </svg>
    );
  }

  if (category === "tui_xach") {
    return (
      <svg viewBox="0 0 120 120" fill="none" className="h-full w-full drop-shadow-sm">
        <path
          d="M44 38C44 25 50 18 60 18C70 18 76 25 76 38"
          stroke={palette.stroke}
          strokeWidth="4"
          strokeLinecap="round"
        />
        <rect
          x="24"
          y="38"
          width="72"
          height="62"
          rx="14"
          fill={palette.fill}
          stroke={palette.stroke}
          strokeWidth="2.5"
        />
        <path
          d="M24 56H96"
          stroke={palette.detail}
          strokeWidth="2"
        />
        <rect
          x="52"
          y="51"
          width="16"
          height="10"
          rx="3"
          fill={palette.shade}
          stroke={palette.detail}
          strokeWidth="1.8"
        />
      </svg>
    );
  }

  if (category === "ao_thun") {
    return (
      <svg viewBox="0 0 120 120" fill="none" className="h-full w-full drop-shadow-sm">
        <path
          d="M38 22L20 36L28 54L38 48V102H82V48L92 54L100 36L82 22L72 28C68 33 52 33 48 28L38 22Z"
          fill={palette.fill}
          stroke={palette.stroke}
          strokeWidth="2.5"
          strokeLinejoin="round"
        />
        <path
          d="M47 26C52 34 68 34 73 26"
          stroke={palette.detail}
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  // Mặc định: Áo sơ mi tay dài (ao_so_mi / khac)
  return (
    <svg viewBox="0 0 120 120" fill="none" className="h-full w-full drop-shadow-sm">
      {/* Tay áo & thân áo */}
      <path
        d="M42 20L18 34L12 78L26 82L34 50V104H86V50L94 82L108 78L102 34L78 20L60 32L42 20Z"
        fill={palette.fill}
        stroke={palette.stroke}
        strokeWidth="2.4"
        strokeLinejoin="round"
      />
      {/* Cổ áo sơ mi */}
      <path
        d="M42 20L52 38L60 30L68 38L78 20"
        fill={palette.shade}
        stroke={palette.stroke}
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
      {/* Nẹp cúc áo */}
      <path d="M60 31V104" stroke={palette.detail} strokeWidth="1.6" />
      <circle cx="60" cy="46" r="2" fill={palette.detail} />
      <circle cx="60" cy="60" r="2" fill={palette.detail} />
      <circle cx="60" cy="74" r="2" fill={palette.detail} />
      <circle cx="60" cy="88" r="2" fill={palette.detail} />
      {/* Túi ngực nhỏ */}
      <path
        d="M68 46H79V57L73.5 60L68 57V46Z"
        fill={palette.shade}
        stroke={palette.stroke}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ProductVisual({
  offer,
  recommendedSize,
  compact = false,
}: ProductVisualProps) {
  const image = offer.image_url?.startsWith("https://") ? offer.image_url : null;
  const [failedImageUrl, setFailedImageUrl] = useState<string | null>(null);
  const showImage = image !== null && failedImageUrl !== image;

  if (compact) {
    return (
      <div className="relative flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-slate-200/80 bg-gradient-to-b from-slate-50 to-slate-100/90 p-1.5">
        {showImage ? (
          <Image
            src={image}
            alt={offer.title}
            fill
            unoptimized
            sizes="64px"
            className="object-contain p-1"
            referrerPolicy="no-referrer"
            onError={() => setFailedImageUrl(image)}
          />
        ) : (
          <GarmentSvg category={offer.category} color={offer.color} />
        )}
      </div>
    );
  }

  return (
    <div className="relative flex aspect-[16/10] w-full items-center justify-center overflow-hidden bg-gradient-to-br from-slate-50 via-teal-50/30 to-slate-100">
      {showImage ? (
        <Image
          src={image}
          alt={offer.title}
          fill
          unoptimized
          sizes="(max-width: 640px) 100vw, 520px"
          className="object-contain p-2"
          referrerPolicy="no-referrer"
          onError={() => setFailedImageUrl(image)}
        />
      ) : (
        <div className="h-36 w-36 py-2">
          <GarmentSvg category={offer.category} color={offer.color} />
        </div>
      )}

      {/* Nhãn màu & size nổi gọn trên góc ảnh */}
      <div className="pointer-events-none absolute bottom-2.5 left-3 flex flex-wrap items-center gap-1.5">
        <span className="rounded-full bg-white/90 px-2.5 py-0.5 text-xs font-bold text-slate-800 shadow-sm ring-1 ring-black/5 backdrop-blur-sm">
          {offer.color_label}
        </span>
        {offer.material ? (
          <span className="rounded-full bg-white/85 px-2.5 py-0.5 text-xs font-medium text-slate-600 shadow-sm ring-1 ring-black/5 backdrop-blur-sm">
            {offer.material}
          </span>
        ) : null}
      </div>

      {recommendedSize ? (
        <span className="pointer-events-none absolute right-3 top-2.5 rounded-full bg-teal-700 px-2.5 py-0.5 text-xs font-bold text-white shadow-sm">
          Size {recommendedSize}
        </span>
      ) : null}
    </div>
  );
}
