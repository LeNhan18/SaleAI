"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, transcribe } from "@/lib/api";
import { CATEGORY_SAMPLE_PROMPTS, getClarificationQuestion } from "@/lib/labels";
import { SaleMascot } from "./SaleMascot";
import { VoiceOrb, type VoiceOrbState } from "./VoiceOrb";

export type VoiceRequestBoxProps = {
  hasIntent: boolean;
  isBusy: boolean;
  needsClarification: string[];
  onSubmitText: (text: string) => void;
  onUserInputStart?: () => void;
};

const MAX_RECORD_SECONDS = 60;
const HOLD_THRESHOLD_MS = 400;

export function VoiceRequestBox({
  hasIntent,
  isBusy,
  needsClarification,
  onSubmitText,
  onUserInputStart,
}: VoiceRequestBoxProps) {
  const [voiceState, setVoiceState] = useState<"idle" | "recording" | "transcribing">("idle");
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const [transcript, setTranscript] = useState("");
  const [isEditingTranscript, setIsEditingTranscript] = useState(false);
  const [typedText, setTypedText] = useState("");

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number | null>(null);
  const smoothedLevelRef = useRef(0);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const pointerDownAtRef = useRef<number | null>(null);
  const suppressClickRef = useRef(false);
  const cancelNextTranscribeRef = useRef(false);
  const transcriptInputRef = useRef<HTMLTextAreaElement | null>(null);
  const typedInputRef = useRef<HTMLInputElement | null>(null);

  function stopAudioAnalysis() {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    analyserRef.current = null;
    if (audioCtxRef.current) {
      void audioCtxRef.current.close().catch(() => {
        // Bỏ qua nếu AudioContext đã đóng
      });
      audioCtxRef.current = null;
    }
    smoothedLevelRef.current = 0;
    setAudioLevel(0);
  }

  function stopStream() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    stopAudioAnalysis();
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
      }
      if (audioCtxRef.current) {
        void audioCtxRef.current.close().catch(() => {});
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

  function startAudioAnalysis(stream: MediaStream) {
    if (typeof window === "undefined" || typeof window.AudioContext === "undefined") {
      return;
    }
    try {
      const audioCtx = new window.AudioContext();
      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.8;
      source.connect(analyser);

      audioCtxRef.current = audioCtx;
      analyserRef.current = analyser;
      const samples = new Uint8Array(analyser.frequencyBinCount);

      const tick = () => {
        const currentAnalyser = analyserRef.current;
        if (!currentAnalyser) return;
        currentAnalyser.getByteTimeDomainData(samples);
        let sumSquares = 0;
        for (let i = 0; i < samples.length; i += 1) {
          const normalized = (samples[i] - 128) / 128;
          sumSquares += normalized * normalized;
        }
        const rms = Math.sqrt(sumSquares / samples.length);
        const amplified = Math.min(1, rms * 3.2);
        const nextLevel = smoothedLevelRef.current * 0.65 + amplified * 0.35;
        smoothedLevelRef.current = nextLevel;
        setAudioLevel(nextLevel);
        rafRef.current = requestAnimationFrame(tick);
      };

      rafRef.current = requestAnimationFrame(tick);
    } catch {
      // Nếu trình duyệt không khởi tạo được AudioContext thì giữ orb pulse nhẹ mặc định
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
    onUserInputStart?.();
    setVoiceError(null);
    cancelNextTranscribeRef.current = false;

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
      startAudioAnalysis(stream);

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
        const wasCancelled = cancelNextTranscribeRef.current;
        cancelNextTranscribeRef.current = false;
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        chunksRef.current = [];
        if (wasCancelled) {
          setVoiceState("idle");
          setRecordSeconds(0);
          return;
        }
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

  function switchToTyping() {
    if (voiceState === "recording") {
      cancelNextTranscribeRef.current = true;
      stopRecording();
    }
    setTimeout(() => {
      typedInputRef.current?.focus();
    }, 50);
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
  const isFullScreenVoice = isRecording || isTranscribing;
  const hasCompletedTurn = Boolean(transcript) || hasIntent;

  const orbState: VoiceOrbState = isRecording
    ? "listening"
    : isTranscribing || isBusy
      ? "processing"
      : hasCompletedTurn
        ? "done"
        : "idle";

  return (
    <>
      {/* Chế độ voice toàn màn hình kiểu ChatGPT khi đang nghe / đang chuyển giọng nói */}
      {isFullScreenVoice ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Chế độ giọng nói SaleAI"
          className="fixed inset-0 z-40 flex flex-col items-center justify-between bg-gradient-to-b from-teal-50 via-white to-teal-100/80 px-6 py-10"
        >
          <div className="flex flex-col items-center gap-2 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-100 px-3 py-1 text-xs font-bold text-teal-800">
              SaleAI Voice
            </span>
            <SaleMascot mood={isRecording ? "listening" : "thinking"} size="sm" />
          </div>

          <div className="flex flex-col items-center">
            <VoiceOrb
              state={orbState}
              audioLevel={audioLevel}
              disabled={isTranscribing}
              onPointerDown={handleMicPointerDown}
              onPointerUp={handleMicPointerUp}
              onClick={handleMicClick}
            />

            <p
              role="status"
              aria-live="polite"
              className="mt-10 text-lg font-bold text-teal-900"
            >
              {isRecording ? `Đang nghe… ${recordSeconds}s` : "Đang chuyển giọng nói thành chữ…"}
            </p>
            <p className="mt-1.5 text-sm text-slate-600">
              {isRecording
                ? "Chạm vào hình cầu hoặc thả tay để dừng"
                : "Đợi một chút nhé…"}
            </p>
          </div>

          <div className="flex w-full max-w-xs flex-col gap-2.5">
            {isRecording ? (
              <button
                type="button"
                onClick={stopRecording}
                className="inline-flex min-h-[48px] w-full items-center justify-center rounded-2xl bg-teal-700 px-5 py-3 text-base font-bold text-white shadow-md transition hover:bg-teal-800 active:scale-[0.99]"
              >
                Dừng &amp; xử lý
              </button>
            ) : null}

            <button
              type="button"
              onClick={switchToTyping}
              disabled={isTranscribing}
              className="inline-flex min-h-[44px] w-full items-center justify-center rounded-2xl border border-teal-200 bg-white/90 px-4 py-2.5 text-sm font-semibold text-teal-900 transition hover:bg-teal-50 disabled:opacity-50"
            >
              Chuyển sang gõ chữ
            </button>
          </div>
        </div>
      ) : null}

      <section className="rounded-2xl border border-teal-100 bg-white p-4 shadow-sm transition-all duration-300">
        {orbState === "done" ? (
          /* Trạng thái done: orb thu nhỏ, nhường chỗ cho transcript và chip điều kiện */
          <div className="flex items-center gap-3.5">
            <VoiceOrb
              state="done"
              audioLevel={0}
              disabled={isBusy}
              onPointerDown={handleMicPointerDown}
              onPointerUp={handleMicPointerUp}
              onClick={handleMicClick}
            />
            <div className="min-w-0 flex-1">
              <h1 className="text-base font-extrabold text-slate-900">
                {hasIntent ? "Đổi yêu cầu bằng giọng nói" : "Chạm orb để nói lại"}
              </h1>
              <p className="mt-0.5 text-xs text-slate-600">
                {hasIntent
                  ? "Nói điều muốn đổi, SaleAI giữ nguyên các điều kiện còn lại."
                  : "Kiểm tra lại câu vừa nói hoặc gõ trực tiếp bên dưới."}
              </p>
            </div>
          </div>
        ) : (
          /* Trạng thái idle / processing: orb lớn làm trọng tâm tối giản */
          <div className="flex flex-col items-center py-4 text-center">
            <div className="mb-2 inline-flex items-center gap-2 rounded-full bg-teal-50 px-3 py-1 text-xs font-semibold text-teal-800 ring-1 ring-inset ring-teal-200/70">
              <SaleMascot mood={orbState === "processing" ? "thinking" : "happy"} size="xs" />
              <span>
                {orbState === "processing"
                  ? "Mình đang kiểm tra giúp bạn…"
                  : "Chào bạn! Mình giúp chọn đúng size & đúng giá nhé"}
              </span>
            </div>
            <h1 className="text-lg font-extrabold text-slate-900">
              {hasIntent ? "Đổi yêu cầu bằng giọng nói" : "Bạn cần mua gì hôm nay?"}
            </h1>
            <p className="mt-1 max-w-xs text-sm text-slate-600">
              {orbState === "processing"
                ? "Đang phân tích yêu cầu của bạn…"
                : "Chạm hoặc nhấn giữ để nói — SaleAI kiểm tra size, tổng tiền và hạn giao."}
            </p>

            <div className="my-7 flex items-center justify-center">
              <VoiceOrb
                state={orbState}
                audioLevel={audioLevel}
                disabled={isBusy || isTranscribing}
                onPointerDown={handleMicPointerDown}
                onPointerUp={handleMicPointerUp}
                onClick={handleMicClick}
              />
            </div>

            <button
              type="button"
              onClick={switchToTyping}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-4 py-2 text-sm font-semibold text-teal-800 transition hover:bg-teal-100"
            >
              <span>Gõ yêu cầu thay thế</span>
            </button>
          </div>
        )}

        {voiceError ? (
          <p role="alert" className="mt-3 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {voiceError}
          </p>
        ) : null}

        {/* Transcript ngay dưới orb, chạm để sửa, nút Dùng câu này */}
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
                  className="min-h-[44px] rounded-lg px-2.5 text-xs font-semibold text-teal-700 hover:bg-teal-100"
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
                className="mt-1 block min-h-[44px] w-full rounded-lg px-1 py-1.5 text-left text-base font-medium leading-relaxed text-slate-900 hover:bg-white/60"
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
            <p>{getClarificationQuestion(needsClarification)}</p>
            {needsClarification.includes("category") ? (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {CATEGORY_SAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={isBusy}
                    onClick={() => {
                      setTranscript(prompt);
                      setIsEditingTranscript(false);
                      onSubmitText(prompt);
                    }}
                    className="min-h-[44px] rounded-full border border-amber-300 bg-white px-3.5 py-2 text-left text-xs font-medium text-teal-800 transition hover:bg-teal-50 disabled:opacity-50"
                  >
                    “{prompt}”
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Ô gõ chữ thay thế (luôn có sẵn) */}
        <form onSubmit={handleTypedSubmit} className="mt-4">
          <label htmlFor="shop-text-input" className="sr-only">
            Gõ yêu cầu mua sắm
          </label>
          <div className="flex gap-2">
            <input
              ref={typedInputRef}
              id="shop-text-input"
              type="text"
              value={typedText}
              onChange={(e) => {
                onUserInputStart?.();
                setTypedText(e.target.value);
              }}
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
            className="min-h-[44px] rounded-full border border-teal-200 bg-teal-50/70 px-3.5 py-2 text-left text-xs font-medium text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
          >
            “{demoSuggestion}”
          </button>
        </div>
      </section>
    </>
  );
}
