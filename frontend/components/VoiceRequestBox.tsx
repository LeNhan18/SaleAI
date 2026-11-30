"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, transcribe } from "@/lib/api";
import { getClarificationQuestion } from "@/lib/labels";

export type VoiceRequestBoxProps = {
  hasIntent: boolean;
  isBusy: boolean;
  needsClarification: string[];
  onSubmitText: (text: string) => void;
};

const MAX_RECORD_SECONDS = 60;
const HOLD_THRESHOLD_MS = 400;

export function VoiceRequestBox({
  hasIntent,
  isBusy,
  needsClarification,
  onSubmitText,
}: VoiceRequestBoxProps) {
  const [voiceState, setVoiceState] = useState<"idle" | "recording" | "transcribing">("idle");
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const [transcript, setTranscript] = useState("");
  const [isEditingTranscript, setIsEditingTranscript] = useState(false);
  const [typedText, setTypedText] = useState("");

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pointerDownAtRef = useRef<number | null>(null);
  const suppressClickRef = useRef(false);
  const transcriptInputRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  useEffect(() => {
    if (isEditingTranscript && transcriptInputRef.current) {
      transcriptInputRef.current.focus();
      const len = transcriptInputRef.current.value.length;
      transcriptInputRef.current.setSelectionRange(len, len);
    }
  }, [isEditingTranscript]);

  function stopStream() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }

  async function sendAudioToTranscribe(blob: Blob) {
    setVoiceState("transcribing");
    setVoiceError(null);
    try {
      const res = await transcribe(blob);
      setTranscript(res.transcript);
      setIsEditingTranscript(false);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Chưa nhận diện được giọng nói. Bạn gõ yêu cầu ở ô bên dưới nhé.";
      setVoiceError(msg);
    } finally {
      setVoiceState("idle");
      setRecordSeconds(0);
    }
  }

  async function startRecording() {
    if (isBusy || voiceState !== "idle") return;
    setVoiceError(null);

    const isMockMode = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== "function" ||
      typeof MediaRecorder === "undefined"
    ) {
      if (isMockMode) {
        await sendAudioToTranscribe(new Blob([], { type: "audio/webm" }));
        return;
      }
      setVoiceError("Trình duyệt không hỗ trợ ghi âm. Bạn gõ yêu cầu ở ô bên dưới nhé.");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];

      const preferredType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = preferredType
        ? new MediaRecorder(stream, { mimeType: preferredType })
        : new MediaRecorder(stream);

      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) {
          chunksRef.current.push(ev.data);
        }
      };

      recorder.onstop = () => {
        stopStream();
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        chunksRef.current = [];
        void sendAudioToTranscribe(blob);
      };

      recorderRef.current = recorder;
      recorder.start();
      setVoiceState("recording");
      setRecordSeconds(0);

      timerRef.current = setInterval(() => {
        setRecordSeconds((prev) => {
          const next = prev + 1;
          if (next >= MAX_RECORD_SECONDS) {
            stopRecording();
          }
          return next;
        });
      }, 1000);
    } catch {
      stopStream();
      if (isMockMode) {
        await sendAudioToTranscribe(new Blob([], { type: "audio/webm" }));
        return;
      }
      setVoiceError("Không truy cập được micro. Bạn cấp quyền micro hoặc gõ yêu cầu bên dưới nhé.");
    }
  }

  function stopRecording() {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    } else {
      stopStream();
      setVoiceState("idle");
    }
  }

  function handleMicPointerDown() {
    if (isBusy || voiceState === "transcribing") return;
    if (voiceState === "idle") {
      pointerDownAtRef.current = Date.now();
      suppressClickRef.current = false;
      void startRecording();
    }
  }

  function handleMicPointerUp() {
    if (pointerDownAtRef.current === null) return;
    const heldMs = Date.now() - pointerDownAtRef.current;
    pointerDownAtRef.current = null;
    if (voiceState === "recording" && heldMs >= HOLD_THRESHOLD_MS) {
      suppressClickRef.current = true;
      stopRecording();
    }
  }

  function handleMicClick() {
    if (suppressClickRef.current) {
      suppressClickRef.current = false;
      return;
    }
    if (isBusy || voiceState === "transcribing") return;
    if (voiceState === "recording") {
      stopRecording();
    } else {
      void startRecording();
    }
  }

  function handleUseTranscript() {
    const clean = transcript.trim();
    if (!clean || isBusy) return;
    setIsEditingTranscript(false);
    onSubmitText(clean);
  }

  function handleTypedSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const clean = typedText.trim();
    if (!clean || isBusy) return;
    setTranscript(clean);
    setIsEditingTranscript(false);
    setTypedText("");
    onSubmitText(clean);
  }

  const demoSuggestion = hasIntent
    ? "Đổi sang xanh nhạt, giữ mọi thứ khác."
    : "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.";

  const isRecording = voiceState === "recording";
  const isTranscribing = voiceState === "transcribing";

  return (
    <section className="rounded-2xl border border-pink-100 bg-white p-4 shadow-sm">
      <div className="text-center">
        <h1 className="text-lg font-extrabold text-slate-900">
          {hasIntent ? "Đổi yêu cầu bằng giọng nói" : "Bạn cần mua gì hôm nay?"}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          {hasIntent
            ? "Nói điều muốn đổi, SaleAI giữ nguyên các điều kiện còn lại."
            : "Nói hoặc gõ yêu cầu — SaleAI kiểm tra size, tổng tiền cả ship và hạn giao."}
        </p>
      </div>

      {/* Nút mic lớn: chạm để bật/tắt hoặc nhấn giữ để ghi */}
      <div className="mt-4 flex flex-col items-center">
        <button
          type="button"
          onPointerDown={handleMicPointerDown}
          onPointerUp={handleMicPointerUp}
          onPointerCancel={handleMicPointerUp}
          onClick={handleMicClick}
          disabled={isBusy || isTranscribing}
          aria-label={
            isRecording
              ? "Dừng ghi âm"
              : isTranscribing
                ? "Đang chuyển giọng nói thành chữ"
                : "Chạm hoặc giữ để nói yêu cầu"
          }
          aria-pressed={isRecording}
          className={`relative flex h-20 w-20 items-center justify-center rounded-full shadow-md transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-700 active:scale-95 disabled:cursor-not-allowed disabled:opacity-60 ${
            isRecording
              ? "bg-rose-600 text-white ring-8 ring-rose-100"
              : "bg-teal-700 text-white hover:bg-teal-800 ring-8 ring-teal-50"
          }`}
        >
          {isRecording ? (
            <span
              aria-hidden="true"
              className="absolute inset-0 animate-ping rounded-full bg-rose-400/40"
            />
          ) : null}

          {isTranscribing ? (
            <span
              aria-hidden="true"
              className="h-7 w-7 animate-spin rounded-full border-4 border-white/30 border-t-white"
            />
          ) : isRecording ? (
            <svg
              aria-hidden="true"
              viewBox="0 0 24 24"
              fill="currentColor"
              className="relative h-8 w-8"
            >
              <rect x="6" y="6" width="12" height="12" rx="2.5" />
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
              className="relative h-8 w-8"
            >
              <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
              <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
              <line x1="12" x2="12" y1="19" y2="22" />
            </svg>
          )}
        </button>

        <p
          role="status"
          aria-live="polite"
          className={`mt-2.5 text-sm font-medium ${
            isRecording ? "text-rose-700" : "text-slate-600"
          }`}
        >
          {isRecording
            ? `Đang nghe… ${recordSeconds}s (chạm để dừng)`
            : isTranscribing
              ? "Đang chuyển giọng nói thành chữ…"
              : "Chạm hoặc nhấn giữ micro để nói"}
        </p>
      </div>

      {voiceError ? (
        <p role="alert" className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {voiceError}
        </p>
      ) : null}

      {/* Transcript ngay dưới mic, chạm để sửa, nút Dùng câu này */}
      {transcript ? (
        <div className="mt-4 rounded-xl border border-teal-200 bg-teal-50/50 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-teal-800">
              Lời bạn nói
            </span>
            {!isEditingTranscript ? (
              <button
                type="button"
                onClick={() => setIsEditingTranscript(true)}
                className="min-h-[36px] rounded-lg px-2 text-xs font-semibold text-teal-700 hover:bg-teal-100"
              >
                Chạm để sửa
              </button>
            ) : null}
          </div>

          {isEditingTranscript ? (
            <textarea
              ref={transcriptInputRef}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              rows={2}
              aria-label="Chỉnh sửa nội dung vừa nói"
              className="mt-1.5 w-full rounded-xl border border-teal-300 bg-white px-3 py-2 text-base text-slate-900 focus:border-teal-600 focus:outline-none"
            />
          ) : (
            <button
              type="button"
              onClick={() => setIsEditingTranscript(true)}
              className="mt-1 block w-full rounded-lg px-1 py-1 text-left text-base font-medium leading-relaxed text-slate-900 hover:bg-white/60"
            >
              “{transcript}”
            </button>
          )}

          <div className="mt-2.5 flex items-center gap-2">
            <button
              type="button"
              onClick={handleUseTranscript}
              disabled={isBusy || !transcript.trim()}
              className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isBusy ? "Đang phân tích…" : "Dùng câu này"}
            </button>
            <button
              type="button"
              onClick={() => {
                setTranscript("");
                setIsEditingTranscript(false);
              }}
              disabled={isBusy}
              className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
            >
              Xoá
            </button>
          </div>
        </div>
      ) : null}

      {/* Hỏi lại ngắn gọn khi thiếu dữ kiện bắt buộc */}
      {needsClarification.length > 0 ? (
        <div
          role="status"
          aria-live="polite"
          className="mt-3 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-3 text-sm font-medium text-amber-950"
        >
          {getClarificationQuestion(needsClarification)}
        </div>
      ) : null}

      {/* Ô gõ chữ thay thế (luôn có) */}
      <form onSubmit={handleTypedSubmit} className="mt-4">
        <label htmlFor="shop-text-input" className="sr-only">
          Gõ yêu cầu mua sắm
        </label>
        <div className="flex gap-2">
          <input
            id="shop-text-input"
            type="text"
            value={typedText}
            onChange={(e) => setTypedText(e.target.value)}
            disabled={isBusy}
            placeholder={
              hasIntent
                ? "Gõ điều muốn đổi (vd: Đổi sang xanh nhạt)…"
                : "Hoặc gõ yêu cầu (vd: Áo sơ mi dưới 500k)…"
            }
            className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-base text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            disabled={isBusy || !typedText.trim()}
            className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-xl bg-teal-700 px-4 text-sm font-bold text-white transition hover:bg-teal-800 active:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Tìm
          </button>
        </div>
      </form>

      {/* Gợi ý nhanh 1 chạm */}
      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <span className="text-xs font-medium text-slate-500">Gợi ý:</span>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => {
            setTranscript(demoSuggestion);
            setIsEditingTranscript(false);
          }}
          className="min-h-[36px] rounded-full border border-teal-200 bg-teal-50/70 px-3 py-1 text-left text-xs font-medium text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
        >
          “{demoSuggestion}”
        </button>
      </div>
    </section>
  );
}
