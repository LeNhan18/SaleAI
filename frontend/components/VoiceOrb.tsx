"use client";

import { useEffect, useRef } from "react";

export type VoiceOrbState = "idle" | "listening" | "processing" | "done";

export type VoiceOrbProps = {
  state: VoiceOrbState;
  audioLevel: number;
  disabled: boolean;
  onPointerDown: () => void;
  onPointerUp: () => void;
  onClick: () => void;
};

type Point = { x: number; y: number };

function traceSmoothClosedBlob(ctx: CanvasRenderingContext2D, points: Point[]) {
  const len = points.length;
  if (len < 3) return;
  const firstMidX = (points[len - 1].x + points[0].x) / 2;
  const firstMidY = (points[len - 1].y + points[0].y) / 2;
  ctx.beginPath();
  ctx.moveTo(firstMidX, firstMidY);
  for (let i = 0; i < len; i += 1) {
    const curr = points[i];
    const next = points[(i + 1) % len];
    const midX = (curr.x + next.x) / 2;
    const midY = (curr.y + next.y) / 2;
    ctx.quadraticCurveTo(curr.x, curr.y, midX, midY);
  }
  ctx.closePath();
}

function buildBlobPoints(
  cx: number,
  cy: number,
  baseR: number,
  deform: number,
  time: number,
  phase: number,
  offsetX: number,
  offsetY: number,
  pointerAngle: number | null,
  pointerStrength: number,
): Point[] {
  const segments = 84;
  const pts: Point[] = [];
  for (let i = 0; i < segments; i += 1) {
    const theta = (i / segments) * Math.PI * 2;
    const wave =
      0.42 * Math.sin(3 * theta + time * 1.45 + phase) +
      0.30 * Math.cos(5 * theta - time * 2.05 + phase * 1.3) +
      0.18 * Math.sin(7 * theta + time * 2.75 - phase * 0.7) +
      0.10 * Math.cos(2 * theta + time * 0.95 + phase * 0.5);

    let pointerBulge = 0;
    if (pointerAngle !== null && pointerStrength > 0.001) {
      const diff = Math.atan2(Math.sin(theta - pointerAngle), Math.cos(theta - pointerAngle));
      pointerBulge = pointerStrength * Math.exp(-(diff * diff) * 2.2);
    }

    const r = baseR * (1 + deform * wave + pointerBulge);
    pts.push({
      x: cx + offsetX + Math.cos(theta) * r,
      y: cy + offsetY + Math.sin(theta) * r,
    });
  }
  return pts;
}

export function VoiceOrb({
  state,
  audioLevel,
  disabled,
  onPointerDown,
  onPointerUp,
  onClick,
}: VoiceOrbProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stateRef = useRef<VoiceOrbState>(state);
  const levelRef = useRef<number>(audioLevel);
  const pointerAngleRef = useRef<number | null>(null);
  const pointerTargetStrengthRef = useRef<number>(0);

  stateRef.current = state;
  levelRef.current = Math.max(0, Math.min(1, audioLevel));

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let rafId = 0;
    let time = 0;
    let smoothDeform = 0.03;
    let smoothLevel = 0;
    let smoothPointer = 0;
    let smoothSpin = 0;
    let lastTs = performance.now();

    const drawFrame = (now: number) => {
      const dt = Math.min(0.05, (now - lastTs) / 1000);
      lastTs = now;

      const curState = stateRef.current;
      const targetLevel = curState === "listening" ? levelRef.current : 0;
      smoothLevel += (targetLevel - smoothLevel) * 0.16;

      // Mức biến dạng mượt từ hình tròn (idle/done) sang khối lỏng hữu cơ (listening/processing)
      const targetDeform =
        curState === "listening"
          ? 0.21 + smoothLevel * 0.24
          : curState === "processing"
            ? 0.16
            : curState === "done"
              ? 0.03
              : 0.045 + smoothPointer * 0.11;

      const targetSpeed =
        curState === "listening"
          ? 2.2 + smoothLevel * 2.6
          : curState === "processing"
            ? 2.4
            : curState === "done"
              ? 0.7
              : 0.95 + smoothPointer * 0.9;

      smoothDeform += (targetDeform - smoothDeform) * 0.085;
      smoothPointer += (pointerTargetStrengthRef.current - smoothPointer) * 0.12;
      if (curState === "processing") {
        smoothSpin += dt * 1.4;
      } else {
        smoothSpin += dt * 0.15;
      }
      time += dt * targetSpeed;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const cssW = canvas.clientWidth || 200;
      const cssH = canvas.clientHeight || 200;
      const targetW = Math.round(cssW * dpr);
      const targetH = Math.round(cssH * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, cssW, cssH);

      const cx = cssW / 2;
      const cy = cssH / 2;
      const breathe =
        curState === "idle"
          ? 1 + Math.sin(time * 1.4) * 0.025
          : curState === "listening"
            ? 1 + smoothLevel * 0.1
            : 1;
      const baseR = Math.min(cssW, cssH) * 0.34 * breathe;

      // 1. Hào quang nền tỏa mềm (dùng bảng màu teal-* hồng MoMo)
      const auraGrad = ctx.createRadialGradient(cx, cy, baseR * 0.25, cx, cy, baseR * 1.42);
      auraGrad.addColorStop(0, "rgba(244, 92, 165, 0.42)");
      auraGrad.addColorStop(0.55, "rgba(255, 148, 199, 0.2)");
      auraGrad.addColorStop(1, "rgba(255, 224, 239, 0)");
      ctx.fillStyle = auraGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 1.42, 0, Math.PI * 2);
      ctx.fill();

      // 2. Lớp lỏng nền sau (sâu, đậm, tạo khối 3D phía sau)
      const backPts = buildBlobPoints(
        cx,
        cy,
        baseR * 1.03,
        smoothDeform * 1.15,
        time * 0.92,
        smoothSpin + 0.6,
        Math.cos(time * 0.7) * baseR * 0.05,
        Math.sin(time * 0.8) * baseR * 0.05,
        pointerAngleRef.current,
        smoothPointer * 0.12,
      );
      const backGrad = ctx.createRadialGradient(
        cx - baseR * 0.35,
        cy - baseR * 0.38,
        baseR * 0.1,
        cx + baseR * 0.15,
        cy + baseR * 0.2,
        baseR * 1.35,
      );
      backGrad.addColorStop(0, "#FF94C7");
      backGrad.addColorStop(0.45, "#D82D8B");
      backGrad.addColorStop(0.82, "#A50064");
      backGrad.addColorStop(1, "#6E0043");

      ctx.save();
      ctx.shadowColor = "rgba(165, 0, 100, 0.32)";
      ctx.shadowBlur = baseR * 0.35;
      traceSmoothClosedBlob(ctx, backPts);
      ctx.fillStyle = backGrad;
      ctx.fill();
      ctx.restore();

      // 3. Lớp lỏng chính ở giữa (bồng bềnh, chuyển sắc mượt)
      const midPts = buildBlobPoints(
        cx,
        cy,
        baseR * 0.93,
        smoothDeform,
        time * 1.08,
        smoothSpin + 2.3,
        Math.sin(time * 0.9) * baseR * 0.04,
        Math.cos(time * 0.75) * baseR * 0.04,
        pointerAngleRef.current,
        smoothPointer * 0.16,
      );
      const midGrad = ctx.createRadialGradient(
        cx - baseR * 0.22,
        cy - baseR * 0.3,
        baseR * 0.08,
        cx + baseR * 0.12,
        cy + baseR * 0.22,
        baseR * 1.15,
      );
      midGrad.addColorStop(0, "#FFE0EF");
      midGrad.addColorStop(0.32, "#F45CA5");
      midGrad.addColorStop(0.72, "#E83E8C");
      midGrad.addColorStop(1, "#A50064");

      traceSmoothClosedBlob(ctx, midPts);
      ctx.fillStyle = midGrad;
      ctx.fill();

      // 4. Lớp nếp gấp ánh sáng phía trước (tạo chiều sâu lỏng 3D kiểu màn hình mẫu)
      const frontPts = buildBlobPoints(
        cx,
        cy,
        baseR * 0.72,
        smoothDeform * 0.92,
        time * 1.28,
        smoothSpin + 4.2,
        Math.cos(time * 1.1) * baseR * 0.08,
        Math.sin(time * 0.95) * baseR * 0.07,
        pointerAngleRef.current,
        smoothPointer * 0.18,
      );
      const frontGrad = ctx.createRadialGradient(
        cx + baseR * 0.18,
        cy + baseR * 0.25,
        baseR * 0.05,
        cx - baseR * 0.1,
        cy - baseR * 0.15,
        baseR * 0.95,
      );
      frontGrad.addColorStop(0, "rgba(255, 240, 247, 0.85)");
      frontGrad.addColorStop(0.42, "rgba(255, 194, 223, 0.45)");
      frontGrad.addColorStop(0.78, "rgba(216, 45, 139, 0.22)");
      frontGrad.addColorStop(1, "rgba(138, 0, 84, 0.05)");

      ctx.save();
      ctx.globalCompositeOperation = "screen";
      traceSmoothClosedBlob(ctx, frontPts);
      ctx.fillStyle = frontGrad;
      ctx.fill();
      ctx.restore();

      // 5. Tâm sâu nhẹ tạo hiệu ứng xoáy lỏng 3D
      const coreGrad = ctx.createRadialGradient(
        cx + Math.sin(time) * baseR * 0.06,
        cy + Math.cos(time * 0.8) * baseR * 0.06,
        baseR * 0.02,
        cx,
        cy,
        baseR * 0.42,
      );
      coreGrad.addColorStop(0, "rgba(110, 0, 67, 0.45)");
      coreGrad.addColorStop(0.55, "rgba(165, 0, 100, 0.15)");
      coreGrad.addColorStop(1, "rgba(165, 0, 100, 0)");
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, baseR * 0.42, 0, Math.PI * 2);
      ctx.fill();

      // 6. Điểm sáng ngọc trai góc trên trái
      const specGrad = ctx.createRadialGradient(
        cx - baseR * 0.28,
        cy - baseR * 0.34,
        baseR * 0.02,
        cx - baseR * 0.28,
        cy - baseR * 0.34,
        baseR * 0.45,
      );
      specGrad.addColorStop(0, "rgba(255, 255, 255, 0.72)");
      specGrad.addColorStop(0.5, "rgba(255, 240, 247, 0.24)");
      specGrad.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx.fillStyle = specGrad;
      ctx.beginPath();
      ctx.arc(cx - baseR * 0.28, cy - baseR * 0.34, baseR * 0.45, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();

      if (!reducedMotion) {
        rafId = requestAnimationFrame(drawFrame);
      }
    };

    rafId = requestAnimationFrame(drawFrame);
    return () => {
      cancelAnimationFrame(rafId);
    };
  }, []);

  function updatePointer(e: React.PointerEvent<HTMLButtonElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const dx = e.clientX - (rect.left + rect.width / 2);
    const dy = e.clientY - (rect.top + rect.height / 2);
    pointerAngleRef.current = Math.atan2(dy, dx);
    pointerTargetStrengthRef.current = 1;
  }

  function clearPointer() {
    pointerTargetStrengthRef.current = 0;
  }

  const isListening = state === "listening";
  const isProcessing = state === "processing";
  const isDone = state === "done";

  const sizeClass = isListening
    ? "h-64 w-64"
    : isDone
      ? "h-16 w-16"
      : isProcessing
        ? "h-52 w-52"
        : "h-56 w-56";

  const ariaLabel = isListening
    ? "Dừng ghi âm"
    : isProcessing
      ? "Đang xử lý yêu cầu giọng nói"
      : isDone
        ? "Chạm hoặc giữ để nói yêu cầu mới"
        : "Chạm hoặc giữ để nói yêu cầu";

  return (
    <button
      type="button"
      onPointerMove={updatePointer}
      onPointerLeave={clearPointer}
      onPointerDown={(e) => {
        updatePointer(e);
        onPointerDown();
      }}
      onPointerUp={() => {
        clearPointer();
        onPointerUp();
      }}
      onPointerCancel={() => {
        clearPointer();
        onPointerUp();
      }}
      onClick={onClick}
      disabled={disabled}
      aria-label={ariaLabel}
      aria-pressed={isListening}
      className={`relative flex items-center justify-center rounded-full transition-all duration-500 ease-out focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-700 active:scale-95 disabled:cursor-not-allowed disabled:opacity-80 ${sizeClass}`}
    >
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        className="pointer-events-none h-full w-full"
      />

      {/* Khi thu gọn ở trạng thái done, hiện nhẹ icon mic nhỏ để người dùng biết chạm để nói tiếp */}
      {isDone ? (
        <span className="pointer-events-none absolute inset-0 flex items-center justify-center">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={2.2}
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-5 w-5 text-white drop-shadow"
          >
            <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
            <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            <line x1="12" x2="12" y1="19" y2="22" />
          </svg>
        </span>
      ) : null}
    </button>
  );
}
