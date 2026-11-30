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

  // Map biên độ âm thanh thật (0..1) sang scale và glow khi đang nghe
  const clampedLevel = Math.max(0, Math.min(1, audioLevel));
  const listeningScale = 1 + clampedLevel * 0.34;
  const haloScale = 1.12 + clampedLevel * 0.55;
  const haloOpacity = 0.25 + clampedLevel * 0.5;

  const sizeClass = isListening
    ? "h-48 w-48"
    : isDone
      ? "h-16 w-16"
      : isProcessing
        ? "h-36 w-36"
        : "h-40 w-40";

  const ariaLabel = isListening
    ? "Dừng ghi âm"
    : isProcessing
      ? "Đang xử lý yêu cầu giọng nói"
      : isDone
        ? "Chạm hoặc giữ để nói yêu cầu mới"
        : "Chạm hoặc giữ để nói yêu cầu";

  return (
    <div className="relative flex items-center justify-center">
      {/* Vòng hào quang ngoài phản ứng theo biên độ âm thanh */}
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
          className={`pointer-events-none absolute rounded-full bg-gradient-to-tr from-teal-300 via-teal-400 to-teal-200 blur-2xl transition-transform duration-100 ${
            isListening ? "h-52 w-52" : isProcessing ? "h-40 w-40 orb-halo" : "h-44 w-44 orb-halo"
          }`}
        />
      ) : null}

      {/* Vòng gợn thứ 2 khi đang nghe */}
      {isListening ? (
        <span
          aria-hidden="true"
          style={{
            transform: `scale(${(1.06 + clampedLevel * 0.38).toFixed(3)})`,
            opacity: Number((0.3 + clampedLevel * 0.45).toFixed(2)),
          }}
          className="pointer-events-none absolute h-48 w-48 rounded-full border-2 border-teal-400/70 transition-transform duration-75"
        />
      ) : null}

      {/* Hình cầu gradient chính (chỉ dùng token màu teal-*) */}
      <button
        type="button"
        onPointerDown={onPointerDown}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onClick={onClick}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-pressed={isListening}
        style={
          isListening
            ? { transform: `scale(${listeningScale.toFixed(3)})` }
            : undefined
        }
        className={`relative flex items-center justify-center overflow-hidden rounded-full shadow-xl transition-all duration-300 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-700 active:scale-95 disabled:cursor-not-allowed disabled:opacity-70 ${sizeClass} ${
          state === "idle" ? "orb-breathe" : ""
        } ${
          isDone
            ? "ring-4 ring-teal-100 opacity-90 hover:opacity-100"
            : "ring-8 ring-teal-100/80"
        }`}
      >
        {/* Lớp gradient nền kiểu orb */}
        <span
          aria-hidden="true"
          className={`absolute inset-0 bg-gradient-to-br from-teal-400 via-teal-600 to-teal-900 ${
            isProcessing ? "orb-spin" : ""
          }`}
        />

        {/* Điểm sáng mềm bên trong hình cầu */}
        <span
          aria-hidden="true"
          className={`absolute -left-1/4 -top-1/4 h-3/4 w-3/4 rounded-full bg-teal-200/55 blur-xl ${
            isProcessing ? "orb-spin" : ""
          }`}
        />
        <span
          aria-hidden="true"
          className="absolute -bottom-1/4 -right-1/4 h-2/3 w-2/3 rounded-full bg-teal-950/35 blur-xl"
        />

        {/* Vòng sáng xoay khi processing */}
        {isProcessing ? (
          <span
            aria-hidden="true"
            className="absolute inset-2 rounded-full border-4 border-teal-100/30 border-t-white orb-spin"
          />
        ) : null}

        {/* Biểu tượng tinh gọn ở giữa orb */}
        <span className="relative z-10 flex items-center justify-center text-white drop-shadow-sm">
          {isListening ? (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="currentColor"
              className="h-10 w-10"
            >
              <rect x="6" y="6" width="12" height="12" rx="3" />
            </svg>
          ) : isProcessing ? (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              className={isDone ? "h-6 w-6" : "h-9 w-9"}
            >
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
            </svg>
          ) : (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2.2}
              strokeLinecap="round"
              strokeLinejoin="round"
              className={isDone ? "h-6 w-6" : "h-10 w-10"}
            >
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
              <line x1="12" x2="12" y1="19" y2="22" />
            </svg>
          )}
        </span>
      </button>
    </div>
  );
}
