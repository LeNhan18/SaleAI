"use client";

export type VoiceOrbState = "idle" | "listening" | "processing" | "done";

export type VoiceOrbProps = {
  state: VoiceOrbState;
  audioLevel: number;
  disabled: boolean;
  onPointerDown: () => void;
  onPointerUp: () => void;
  onClick: () => void;
};

const WAVE_WEIGHTS = [0.45, 0.85, 1, 0.78, 0.5];

export function VoiceOrb({
  state,
  audioLevel,
  disabled,
  onPointerDown,
  onPointerUp,
  onClick,
}: VoiceOrbProps) {
  const isListening = state === "listening";
  const isProcessing = state === "processing";
  const isDone = state === "done";

  // Map biên độ âm thanh thật (0..1) sang scale & độ sáng hào quang
  const level = Math.max(0, Math.min(1, audioLevel));
  const listeningScale = 1 + level * 0.28;
  const haloScale = 1.05 + level * 0.45;
  const haloOpacity = 0.42 + level * 0.48;

  const sizeClass = isListening
    ? "h-52 w-52"
    : isDone
      ? "h-14 w-14"
      : isProcessing
        ? "h-40 w-40"
        : "h-44 w-44";

  const ariaLabel = isListening
    ? "Dừng ghi âm"
    : isProcessing
      ? "Đang xử lý yêu cầu giọng nói"
      : isDone
        ? "Chạm hoặc giữ để nói yêu cầu mới"
        : "Chạm hoặc giữ để nói yêu cầu";

  return (
    <div className="relative flex items-center justify-center">
      {/* Hào quang tỏa mềm (không viền cứng) */}
      {!isDone ? (
        <span
          aria-hidden="true"
          style={
            isListening
              ? {
                  transform: `scale(${haloScale.toFixed(3)})`,
                  opacity: Number(haloOpacity.toFixed(2)),
                }
              : undefined
          }
          className={`pointer-events-none absolute rounded-full bg-gradient-to-tr from-teal-300 via-teal-400 to-teal-200 blur-3xl transition-transform duration-100 ${
            isListening
              ? "h-60 w-60"
              : isProcessing
                ? "h-44 w-44 orb-halo"
                : "h-48 w-48 orb-halo"
          }`}
        />
      ) : null}

      {/* Vòng sóng âm lan tỏa mềm khi đang nghe */}
      {isListening ? (
        <span
          aria-hidden="true"
          style={{
            transform: `scale(${(1.06 + level * 0.34).toFixed(3)})`,
            opacity: Number((0.28 + level * 0.45).toFixed(2)),
          }}
          className="pointer-events-none absolute h-52 w-52 rounded-full bg-teal-300/35 blur-md transition-transform duration-75"
        />
      ) : null}

      {/* Hình cầu lỏng 3D kiểu ChatGPT Voice Mode (chỉ dùng bảng màu teal-*) */}
      <button
        type="button"
        onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onClick={onClick}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-pressed={isListening}
        style={{
          transform: isListening ? `scale(${listeningScale.toFixed(3)})` : undefined,
          boxShadow: isDone
            ? "0 8px 20px -6px rgba(165, 0, 100, 0.45), inset 0 2px 6px rgba(255, 255, 255, 0.65)"
            : "0 22px 48px -12px rgba(216, 45, 139, 0.55), 0 8px 20px -8px rgba(165, 0, 100, 0.35), inset 0 4px 18px rgba(255, 255, 255, 0.72), inset 0 -14px 28px rgba(110, 0, 67, 0.45)",
        }}
        className={`group relative flex items-center justify-center overflow-hidden rounded-full bg-gradient-to-b from-teal-100 via-teal-400 to-teal-700 transition-all duration-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-700 active:scale-95 disabled:cursor-not-allowed disabled:opacity-75 ${sizeClass} ${
          state === "idle" ? "orb-breathe" : ""
        } ${isDone ? "opacity-90 hover:opacity-100" : ""}`}
      >
        {/* Lớp mây màu lỏng chuyển động bên trong hình cầu */}
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 ${isProcessing ? "orb-spin" : ""}`}
        >
          {/* Mây hồng đậm cuộn sâu */}
          <span
            className={`absolute left-[10%] top-[25%] h-[78%] w-[78%] rounded-full bg-teal-700/85 blur-2xl ${
              isListening || isProcessing ? "orb-blob-fast-a" : "orb-blob-a"
            }`}
          />
          {/* Mây hồng tươi sáng */}
          <span
            className={`absolute right-[6%] top-[6%] h-[72%] w-[72%] rounded-full bg-teal-400/90 blur-xl ${
              isListening || isProcessing ? "orb-blob-fast-b" : "orb-blob-b"
            }`}
          />
          {/* Mây ánh ngọc trai hồng phấn */}
          <span className="orb-blob-c absolute left-[18%] top-[2%] h-[58%] w-[64%] rounded-full bg-white/75 blur-xl" />
          {/* Ánh phản quang đáy cầu */}
          <span className="absolute -bottom-[10%] right-[12%] h-[42%] w-[58%] rounded-full bg-teal-200/70 blur-lg" />
        </span>

        {/* Điểm sáng thuỷ tinh 3D góc trên trái */}
        <span
          aria-hidden="true"
          className="pointer-events-none absolute left-[16%] top-[10%] h-[28%] w-[46%] -rotate-12 rounded-full bg-gradient-to-b from-white/75 to-white/0 blur-[2px]"
        />

        {/* Vòng sáng xoay mượt khi processing */}
        {isProcessing ? (
          <span
            aria-hidden="true"
            className="orb-spin pointer-events-none absolute inset-1.5 rounded-full border-2 border-white/20 border-t-white/90"
          />
        ) : null}

        {/* Thanh sóng âm tinh gọn ở tâm orb (hoặc icon mic nhỏ khi thu gọn done) */}
        <span className="relative z-10 flex items-center justify-center">
          {isDone ? (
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
          ) : (
            <span className="flex h-10 items-center gap-1.5" aria-hidden="true">
              {WAVE_WEIGHTS.map((weight, idx) => {
                const barHeight = isListening
                  ? Math.round(12 + (0.25 + level * 0.75) * weight * 30)
                  : isProcessing
                    ? 16
                    : Math.round(14 + weight * 16);
                return (
                  <span
                    key={idx}
                    style={{
                      height: `${barHeight}px`,
                      animationDelay: `${idx * 140}ms`,
                    }}
                    className={`w-1.5 rounded-full bg-white/95 shadow-sm transition-all duration-75 ${
                      !isListening ? "orb-wave" : ""
                    }`}
                  />
                );
              })}
            </span>
          )}
        </span>
      </button>
    </div>
  );
}
