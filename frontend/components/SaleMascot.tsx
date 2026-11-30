"use client";

import { useId } from "react";

export type MascotMood = "happy" | "listening" | "thinking" | "celebrate" | "oops";
export type MascotSize = "xs" | "sm" | "md" | "lg";

export type SaleMascotProps = {
  mood?: MascotMood;
  size?: MascotSize;
  className?: string;
};

const SIZE_MAP: Record<MascotSize, string> = {
  xs: "h-8 w-8",
  sm: "h-11 w-11",
  md: "h-14 w-14",
  lg: "h-20 w-20",
};

const MOTION_MAP: Record<MascotMood, string> = {
  happy: "mascot-float",
  listening: "mascot-bounce",
  thinking: "mascot-tilt",
  celebrate: "mascot-bounce",
  oops: "mascot-float",
};

export function SaleMascot({
  mood = "happy",
  size = "md",
  className = "",
}: SaleMascotProps) {
  const uid = useId();
  const bodyGradId = `${uid}-body`;
  const bellyGradId = `${uid}-belly`;

  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center ${SIZE_MAP[size]} ${MOTION_MAP[mood]} ${className}`}
    >
      <svg viewBox="0 0 80 80" fill="none" className="h-full w-full drop-shadow-sm">
        <defs>
          <linearGradient id={bodyGradId} x1="16" y1="18" x2="64" y2="72" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#FF94C7" />
            <stop offset="55%" stopColor="#E83E8C" />
            <stop offset="100%" stopColor="#A50064" />
          </linearGradient>
          <linearGradient id={bellyGradId} x1="40" y1="30" x2="40" y2="66" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#FFF0F7" />
            <stop offset="100%" stopColor="#FFE0EF" />
          </linearGradient>
        </defs>

        {/* Ngôi sao lấp lánh bên cạnh khi vui / ăn mừng / lắng nghe */}
        {mood === "happy" || mood === "celebrate" || mood === "listening" ? (
          <g className="mascot-sparkle">
            <path
              d="M68 13L70 18L75 20L70 22L68 27L66 22L61 20L66 18L68 13Z"
              fill="#F45CA5"
            />
          </g>
        ) : null}

        {mood === "celebrate" ? (
          <g className="mascot-sparkle">
            <path
              d="M12 18L13.5 21.5L17 23L13.5 24.5L12 28L10.5 24.5L7 23L10.5 21.5L12 18Z"
              fill="#FF94C7"
            />
          </g>
        ) : null}

        {/* Quai túi mua sắm dễ thương ở đỉnh đầu */}
        <path
          d="M30 24C30 15.5 34.5 11 40 11C45.5 11 50 15.5 50 24"
          stroke="#A50064"
          strokeWidth="4.5"
          strokeLinecap="round"
        />

        {/* Hai tai nhỏ tròn xoe */}
        <circle cx="22" cy="28" r="7" fill="#D82D8B" />
        <circle cx="58" cy="28" r="7" fill="#D82D8B" />
        <circle cx="22" cy="28" r="3.5" fill="#FFC2DF" />
        <circle cx="58" cy="28" r="3.5" fill="#FFC2DF" />

        {/* Thân tròn mũm mĩm hình túi đồ dễ thương */}
        <rect x="16" y="22" width="48" height="46" rx="22" fill={`url(#${bodyGradId})`} />

        {/* Mặt sáng bên trong */}
        <rect x="22" y="30" width="36" height="30" rx="15" fill={`url(#${bellyGradId})`} />

        {/* Má hồng */}
        <ellipse cx="28" cy="48" rx="4.2" ry="2.4" fill="#FF94C7" opacity="0.75" />
        <ellipse cx="52" cy="48" rx="4.2" ry="2.4" fill="#FF94C7" opacity="0.75" />

        {/* Mắt theo biểu cảm */}
        {mood === "celebrate" ? (
          <>
            <path
              d="M28 43C29.5 39.5 33.5 39.5 35 43"
              stroke="#4A002D"
              strokeWidth="2.8"
              strokeLinecap="round"
            />
            <path
              d="M45 43C46.5 39.5 50.5 39.5 52 43"
              stroke="#4A002D"
              strokeWidth="2.8"
              strokeLinecap="round"
            />
          </>
        ) : mood === "oops" ? (
          <>
            <circle cx="31.5" cy="42.5" r="3" fill="#4A002D" />
            <circle cx="48.5" cy="42.5" r="3" fill="#4A002D" />
            <circle cx="30.5" cy="41.5" r="1" fill="#FFFFFF" />
            <circle cx="47.5" cy="41.5" r="1" fill="#FFFFFF" />
            {/* Giọt mồ hôi nhỏ dễ thương */}
            <path
              d="M55 34C55 34 58 37.5 58 39.2C58 40.8 56.7 42 55 42C53.3 42 52 40.8 52 39.2C52 37.5 55 34 55 34Z"
              fill="#FFC2DF"
              stroke="#D82D8B"
              strokeWidth="1.2"
            />
          </>
        ) : mood === "thinking" ? (
          <>
            <g className="mascot-blink">
              <circle cx="31.5" cy="40.5" r="3.2" fill="#4A002D" />
              <circle cx="48.5" cy="40.5" r="3.2" fill="#4A002D" />
              <circle cx="32.5" cy="39.3" r="1.1" fill="#FFFFFF" />
              <circle cx="49.5" cy="39.3" r="1.1" fill="#FFFFFF" />
            </g>
            {/* 3 chấm đang suy nghĩ */}
            <circle cx="62" cy="22" r="2.2" fill="#FF94C7" />
            <circle cx="67" cy="17" r="2.8" fill="#E83E8C" />
            <circle cx="72" cy="11" r="3.2" fill="#A50064" />
          </>
        ) : (
          /* happy & listening */
          <g className="mascot-blink">
            <circle cx="31.5" cy="42" r={mood === "listening" ? 3.8 : 3.3} fill="#4A002D" />
            <circle cx="48.5" cy="42" r={mood === "listening" ? 3.8 : 3.3} fill="#4A002D" />
            <circle cx="30.4" cy="40.8" r="1.2" fill="#FFFFFF" />
            <circle cx="47.4" cy="40.8" r="1.2" fill="#FFFFFF" />
            {mood === "listening" ? (
              <>
                <circle cx="32.8" cy="43.2" r="0.7" fill="#FFFFFF" />
                <circle cx="49.8" cy="43.2" r="0.7" fill="#FFFFFF" />
              </>
            ) : null}
          </g>
        )}

        {/* Miệng theo biểu cảm */}
        {mood === "celebrate" ? (
          <path
            d="M35 48.5C36.5 52.5 43.5 52.5 45 48.5"
            stroke="#A50064"
            strokeWidth="2.6"
            strokeLinecap="round"
            fill="#FF94C7"
          />
        ) : mood === "listening" ? (
          <ellipse cx="40" cy="50" rx="3" ry="3.4" fill="#A50064" />
        ) : mood === "thinking" ? (
          <path
            d="M36.5 50.5C38.5 49 41.5 51.5 43.5 50"
            stroke="#4A002D"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        ) : mood === "oops" ? (
          <path
            d="M36 52C38 49.8 42 49.8 44 52"
            stroke="#4A002D"
            strokeWidth="2.4"
            strokeLinecap="round"
          />
        ) : (
          <path
            d="M35.5 48.5C37.2 51.5 42.8 51.5 44.5 48.5"
            stroke="#4A002D"
            strokeWidth="2.5"
            strokeLinecap="round"
          />
        )}

        {/* Hai tay nhỏ dễ thương */}
        {mood === "celebrate" ? (
          <>
            <path d="M16 46L9 38" stroke="#D82D8B" strokeWidth="4.5" strokeLinecap="round" />
            <path d="M64 46L71 38" stroke="#D82D8B" strokeWidth="4.5" strokeLinecap="round" />
          </>
        ) : (
          <>
            <path d="M16 48C12 49 11 53 13 55" stroke="#D82D8B" strokeWidth="4.5" strokeLinecap="round" />
            <path d="M64 48C68 49 69 53 67 55" stroke="#D82D8B" strokeWidth="4.5" strokeLinecap="round" />
          </>
        )}
      </svg>
    </span>
  );
}
