"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  IS_MOCK_MODE,
  getAnonId,
  isAbortError,
  parseIntent,
  transcribe,
  type IntentResponse,
  type ShoppingIntent,
} from "@/lib/api";
import { CATEGORY_SAMPLE_PROMPTS, getClarificationQuestion } from "@/lib/labels";
import {
  WEB_SPEECH_PRIVACY_NOTE,
  isWebSpeechSupported,
  startWebSpeechSession,
  type WebSpeechSession,
} from "@/lib/webSpeech";
import {
  VOICE_STREAM_TIMESLICE_MS,
  isVoiceStreamSupported,
  pickRecordingMimeType,
  startVoiceStream,
  type VoiceStreamSession,
} from "@/lib/voiceStream";
import { SaleMascot } from "./SaleMascot";
import { VoiceOrb, type VoiceOrbState } from "./VoiceOrb";
import { HandsFreeVoice } from "./HandsFreeVoice";

export type VoiceRequestBoxProps = {
  hasIntent: boolean;
  isBusy: boolean;
  needsClarification: string[];
  currentIntent?: ShoppingIntent | null;
  getVoiceContextVersion?: () => number;
  speaking?: boolean;
  onSubmitText: (text: string, prefetched?: IntentResponse) => void | Promise<void | boolean>;
  onUserInputStart?: () => void;
  onVoiceSessionEnd?: () => void;
};

type VoiceSource = "server" | "browser";

type PrefetchState =
  | { status: "idle" }
  | { status: "loading"; text: string }
  | { status: "ready"; text: string; response: IntentResponse };

type VoiceErrorNotice = {
  title: string;
  detail: string;
  offerBrowserFallback: boolean;
};

const MAX_RECORD_SECONDS = 60;
const HOLD_THRESHOLD_MS = 400;
const MOCK_STREAM_PARTIALS = [
  "Tìm áo phỏng vấn",
  "Tìm áo phỏng vấn, dưới 500 nghìn cả ship",
] as const;

function formatStreamServerError(detail: string, webSpeechAvailable: boolean): VoiceErrorNotice {
  const cleanDetail =
    detail.trim() || "Chưa nhận diện được giọng nói. Bạn gõ yêu cầu ở ô bên dưới nhé.";
  const normalized = cleanDetail.toLowerCase();
  const title =
    normalized.includes("nhiều người") || normalized.includes("bận")
      ? "Nhận diện giọng nói đang bận"
      : normalized.includes("hơi nhanh") || normalized.includes("giới hạn")
        ? "Tạm giới hạn lượt giọng nói"
        : normalized.includes("chế độ thử")
          ? "Chưa dùng được giọng nói máy chủ"
          : "Chưa chuyển được giọng nói";
  return {
    title,
    detail: cleanDetail,
    offerBrowserFallback: webSpeechAvailable,
  };
}

function formatTranscribeError(err: unknown, webSpeechAvailable: boolean): VoiceErrorNotice {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      const retryAfter =
        typeof err.retryAfterSeconds === "number" && err.retryAfterSeconds > 0
          ? Math.ceil(err.retryAfterSeconds)
          : null;
      const waitHint = retryAfter
        ? `Đợi khoảng ${retryAfter} giây rồi thử lại, hoặc gõ yêu cầu ở ô bên dưới nhé.`
        : "Đợi vài giây rồi thử lại, hoặc gõ yêu cầu ở ô bên dưới nhé.";
      return {
        title: "Tạm giới hạn lượt giọng nói",
        detail: `Bạn đang gửi hơi nhanh hoặc hệ thống đang có nhiều lượt gọi. ${waitHint}`,
        offerBrowserFallback: webSpeechAvailable,
      };
    }
    if (err.status === 503) {
      return {
        title: "Nhận diện giọng nói đang bận",
        detail: webSpeechAvailable
          ? "Máy chủ nhận diện giọng nói đang bận. Bạn có thể nghe trực tiếp trên trình duyệt hoặc gõ yêu cầu bên dưới nhé."
          : "Máy chủ nhận diện giọng nói đang bận. Bạn đợi vài giây rồi thử lại hoặc gõ yêu cầu bên dưới nhé.",
        offerBrowserFallback: webSpeechAvailable,
      };
    }
    if (err.status === 422) {
      return {
        title: "Chưa dùng được giọng nói máy chủ",
        detail: err.message,
        offerBrowserFallback: webSpeechAvailable,
      };
    }
    return {
      title: "Chưa chuyển được giọng nói",
      detail: err.message,
      offerBrowserFallback: webSpeechAvailable,
    };
  }

  return {
    title: "Chưa chuyển được giọng nói",
    detail: "Chưa nhận diện được giọng nói. Bạn gõ yêu cầu ở ô bên dưới nhé.",
    offerBrowserFallback: webSpeechAvailable,
  };
}

export function VoiceRequestBox({
  hasIntent,
  isBusy,
  needsClarification,
  currentIntent,
  getVoiceContextVersion,
  speaking = false,
  onSubmitText,
  onUserInputStart,
  onVoiceSessionEnd,
}: VoiceRequestBoxProps) {
  const [handsFreeActive, setHandsFreeActive] = useState(false);
  const [voiceState, setVoiceState] = useState<"idle" | "recording" | "transcribing">("idle");
  const [voiceSource, setVoiceSource] = useState<VoiceSource>("server");
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [audioLevel, setAudioLevel] = useState(0);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [voiceError, setVoiceError] = useState<VoiceErrorNotice | null>(null);
  const [webSpeechAvailable, setWebSpeechAvailable] = useState(false);

  const [transcript, setTranscript] = useState("");
  const [isEditingTranscript, setIsEditingTranscript] = useState(false);
  const [typedText, setTypedText] = useState("");
  const [prefetchState, setPrefetchState] = useState<PrefetchState>({ status: "idle" });
  const [isConfirmingPrefetch, setIsConfirmingPrefetch] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number | null>(null);
  const smoothedLevelRef = useRef(0);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const browserLevelTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const webSpeechSessionRef = useRef<WebSpeechSession | null>(null);
  const voiceStreamRef = useRef<VoiceStreamSession | null>(null);
  const streamChunkQueueRef = useRef<Promise<void>>(Promise.resolve());
  const fallbackBlobRef = useRef<Blob | null>(null);
  const mockPreviewTimersRef = useRef<Array<ReturnType<typeof setTimeout>>>([]);
  const pointerDownAtRef = useRef<number | null>(null);
  const suppressClickRef = useRef(false);
  const cancelNextTranscribeRef = useRef(false);
  const transcribeReqIdRef = useRef(0);
  const transcribeAbortRef = useRef<AbortController | null>(null);
  const prefetchAbortRef = useRef<AbortController | null>(null);
  const prefetchPromiseRef = useRef<{
    text: string;
    promise: Promise<IntentResponse | null>;
  } | null>(null);
  const confirmSeqRef = useRef(0);
  const focusTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const transcriptInputRef = useRef<HTMLTextAreaElement | null>(null);
  const typedInputRef = useRef<HTMLInputElement | null>(null);

  const canSpeculate = currentIntent !== undefined || !hasIntent;
  const intentForSpeculate: ShoppingIntent | null = currentIntent ?? null;

  const cancelPrefetch = useCallback(() => {
    confirmSeqRef.current += 1;
    if (prefetchAbortRef.current) {
      prefetchAbortRef.current.abort();
      prefetchAbortRef.current = null;
    }
    prefetchPromiseRef.current = null;
    setPrefetchState({ status: "idle" });
    setIsConfirmingPrefetch(false);
  }, []);

  const startSpeculativePrefetch = useCallback(
    (rawText: string) => {
      cancelPrefetch();
      const clean = rawText.trim();
      if (!clean || !canSpeculate) return;

      const controller = new AbortController();
      prefetchAbortRef.current = controller;
      setPrefetchState({ status: "loading", text: clean });

      const anonId = getAnonId() || null;

      const run = async (): Promise<IntentResponse | null> => {
        try {
          const response = await parseIntent(
            clean,
            intentForSpeculate,
            anonId,
            controller.signal,
          );

          if (controller.signal.aborted || prefetchAbortRef.current !== controller) {
            return null;
          }
          setPrefetchState({ status: "ready", text: clean, response });
          return response;
        } catch (err) {
          // Prefetch chạy nền để tăng cảm giác phản hồi: nếu huỷ (AbortError) hoặc lỗi thì im lặng bỏ qua,
          // luồng chính sẽ gọi lại khi người dùng bấm "Dùng câu này".
          if (isAbortError(err) || controller.signal.aborted) {
            if (prefetchAbortRef.current === controller) {
              setPrefetchState({ status: "idle" });
            }
            return null;
          }
          if (prefetchAbortRef.current === controller) {
            setPrefetchState({ status: "idle" });
          }
          return null;
        }
      };

      prefetchPromiseRef.current = { text: clean, promise: run() };
    },
    [canSpeculate, cancelPrefetch, intentForSpeculate],
  );

  const stopRecordTimer = useCallback(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const stopBrowserLevelPulse = useCallback(() => {
    if (browserLevelTimerRef.current) {
      clearInterval(browserLevelTimerRef.current);
      browserLevelTimerRef.current = null;
    }
  }, []);

  const stopAudioAnalysis = useCallback(() => {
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
  }, []);

  const stopStream = useCallback(() => {
    stopRecordTimer();
    stopBrowserLevelPulse();
    stopAudioAnalysis();
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, [stopAudioAnalysis, stopBrowserLevelPulse, stopRecordTimer]);

  const clearMockPreviewTimers = useCallback(() => {
    for (const timer of mockPreviewTimersRef.current) {
      clearTimeout(timer);
    }
    mockPreviewTimersRef.current = [];
  }, []);

  const abortVoiceStream = useCallback(() => {
    if (voiceStreamRef.current) {
      voiceStreamRef.current.abort();
      voiceStreamRef.current = null;
    }
    fallbackBlobRef.current = null;
    streamChunkQueueRef.current = Promise.resolve();
  }, []);

  const stopServerRecorderImmediately = useCallback(() => {
    cancelNextTranscribeRef.current = true;
    clearMockPreviewTimers();
    abortVoiceStream();
    const recorder = recorderRef.current;
    recorderRef.current = null;
    if (recorder) {
      recorder.ondataavailable = null;
      recorder.onstop = null;
      if (recorder.state !== "inactive") {
        try {
          recorder.stop();
        } catch {
          // Bỏ qua nếu MediaRecorder đã dừng
        }
      }
    }
    chunksRef.current = [];
    stopStream();
  }, [abortVoiceStream, clearMockPreviewTimers, stopStream]);

  const abortBrowserSpeech = useCallback(() => {
    if (webSpeechSessionRef.current) {
      webSpeechSessionRef.current.abort();
      webSpeechSessionRef.current = null;
    }
    stopRecordTimer();
    stopBrowserLevelPulse();
    setInterimTranscript("");
    setAudioLevel(0);
  }, [stopBrowserLevelPulse, stopRecordTimer]);

  useEffect(() => {
    setWebSpeechAvailable(isWebSpeechSupported());
  }, []);

  // Nếu ngữ cảnh intent bên ngoài đổi (chip / hoàn tác), huỷ ngay cache prefetch cũ.
  useEffect(() => {
    cancelPrefetch();
  }, [currentIntent, hasIntent, cancelPrefetch]);

  useEffect(() => {
    return () => {
      transcribeReqIdRef.current += 1;
      confirmSeqRef.current += 1;
      if (transcribeAbortRef.current) {
        transcribeAbortRef.current.abort();
        transcribeAbortRef.current = null;
      }
      if (prefetchAbortRef.current) {
        prefetchAbortRef.current.abort();
        prefetchAbortRef.current = null;
      }
      if (webSpeechSessionRef.current) {
        webSpeechSessionRef.current.abort();
        webSpeechSessionRef.current = null;
      }
      if (voiceStreamRef.current) {
        voiceStreamRef.current.abort();
        voiceStreamRef.current = null;
      }
      fallbackBlobRef.current = null;
      for (const timer of mockPreviewTimersRef.current) {
        clearTimeout(timer);
      }
      mockPreviewTimersRef.current = [];
      if (timerRef.current) clearInterval(timerRef.current);
      if (browserLevelTimerRef.current) clearInterval(browserLevelTimerRef.current);
      if (focusTimerRef.current) clearTimeout(focusTimerRef.current);
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      if (recorderRef.current) {
        recorderRef.current.ondataavailable = null;
        recorderRef.current.onstop = null;
        if (recorderRef.current.state !== "inactive") {
          try {
            recorderRef.current.stop();
          } catch {
            // Bỏ qua nếu MediaRecorder đã dừng
          }
        }
        recorderRef.current = null;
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

  const cancelActiveVoice = useCallback(() => {
    transcribeReqIdRef.current += 1;
    if (transcribeAbortRef.current) {
      transcribeAbortRef.current.abort();
      transcribeAbortRef.current = null;
    }
    abortBrowserSpeech();
    stopServerRecorderImmediately();
    setVoiceState("idle");
    setVoiceSource("server");
    setRecordSeconds(0);
    setInterimTranscript("");
  }, [abortBrowserSpeech, stopServerRecorderImmediately]);

  useEffect(() => {
    if (voiceState === "idle") return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        cancelActiveVoice();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [voiceState, cancelActiveVoice]);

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

  function startRecordCountdown(onLimitReached: () => void) {
    stopRecordTimer();
    setRecordSeconds(0);
    let elapsed = 0;
    timerRef.current = setInterval(() => {
      elapsed += 1;
      setRecordSeconds(elapsed);
      if (elapsed >= MAX_RECORD_SECONDS) {
        stopRecordTimer();
        onLimitReached();
      }
    }, 1000);
  }

  function acceptVoiceTranscript(finalText: string) {
    const clean = finalText.trim();
    if (!clean) return;
    setTranscript(clean);
    setIsEditingTranscript(false);
    setVoiceError(null);
    startSpeculativePrefetch(clean);
  }

  function scheduleMockPartials(reqId: number, delaysMs: readonly [number, number]) {
    clearMockPreviewTimers();
    delaysMs.forEach((ms, idx) => {
      const text = MOCK_STREAM_PARTIALS[idx];
      if (!text) return;
      const timer = setTimeout(() => {
        if (transcribeReqIdRef.current !== reqId) return;
        setInterimTranscript(text);
      }, ms);
      mockPreviewTimersRef.current.push(timer);
    });
  }

  async function sendAudioToTranscribe(
    blob: Blob,
    options?: { simulateStreamPartials?: boolean },
  ) {
    const reqId = ++transcribeReqIdRef.current;
    transcribeAbortRef.current?.abort();
    const controller = new AbortController();
    transcribeAbortRef.current = controller;
    setVoiceState("transcribing");
    setVoiceSource("server");
    setVoiceError(null);
    if (IS_MOCK_MODE && options?.simulateStreamPartials) {
      scheduleMockPartials(reqId, [120, 360]);
    }
    try {
      const res = await transcribe(blob, controller.signal);
      if (transcribeReqIdRef.current !== reqId || controller.signal.aborted) return;
      acceptVoiceTranscript(res.transcript);
    } catch (err) {
      if (
        isAbortError(err) ||
        controller.signal.aborted ||
        transcribeReqIdRef.current !== reqId
      ) {
        return;
      }
      setVoiceError(formatTranscribeError(err, webSpeechAvailable));
    } finally {
      if (transcribeAbortRef.current === controller) {
        transcribeAbortRef.current = null;
      }
      if (transcribeReqIdRef.current === reqId) {
        clearMockPreviewTimers();
        setInterimTranscript("");
        setVoiceState("idle");
        setRecordSeconds(0);
      }
    }
  }

  function dismissTextInputs() {
    setIsEditingTranscript(false);
    transcriptInputRef.current?.blur();
    typedInputRef.current?.blur();
  }

  function startBrowserSpeech() {
    if (isBusy || isConfirmingPrefetch) return;
    dismissTextInputs();
    onUserInputStart?.();
    cancelPrefetch();

    // Huỷ ghi âm máy chủ (giải phóng micro ngay) hoặc yêu cầu transcribe đang chờ nếu chuyển nhanh từ voice mode.
    transcribeReqIdRef.current += 1;
    if (transcribeAbortRef.current) {
      transcribeAbortRef.current.abort();
      transcribeAbortRef.current = null;
    }
    stopServerRecorderImmediately();
    abortBrowserSpeech();

    setVoiceError(null);
    setInterimTranscript("");
    setVoiceSource("browser");
    setVoiceState("recording");
    setAudioLevel(0.24);

    let sessionReceivedFinal = false;
    let sessionHadError = false;

    const session = startWebSpeechSession(
      {
        onStart: () => {
          setAudioLevel(0.28);
        },
        onInterim: (text) => {
          setInterimTranscript(text);
          // Tạo nhịp chuyển động mượt cho VoiceOrb mà không mở thêm MediaStream tranh micro.
          setAudioLevel(0.62);
        },
        onFinal: (finalText) => {
          sessionReceivedFinal = true;
          acceptVoiceTranscript(finalText);
        },
        onError: (message) => {
          sessionHadError = true;
          setVoiceError({
            title: "Nhận diện trên trình duyệt tạm gián đoạn",
            detail: message,
            offerBrowserFallback: false,
          });
        },
        onEnd: () => {
          webSpeechSessionRef.current = null;
          stopRecordTimer();
          stopBrowserLevelPulse();
          setInterimTranscript("");
          setAudioLevel(0);
          setVoiceState("idle");
          setVoiceSource("server");
          setRecordSeconds(0);
          if (!sessionReceivedFinal && !sessionHadError) {
            setVoiceError({
              title: "Chưa nghe rõ câu nói",
              detail: "Bạn thử chạm lại để nói hoặc gõ yêu cầu ở ô bên dưới nhé.",
              offerBrowserFallback: webSpeechAvailable,
            });
          }
        },
      },
      "vi-VN",
    );

    if (!session) {
      setVoiceState("idle");
      setVoiceSource("server");
      setAudioLevel(0);
      return;
    }

    webSpeechSessionRef.current = session;
    browserLevelTimerRef.current = setInterval(() => {
      setAudioLevel((prev) => Math.max(0.2, prev * 0.84));
    }, 180);
    startRecordCountdown(() => {
      webSpeechSessionRef.current?.stop();
    });
  }

  function stopRecording() {
    if (voiceSource === "browser" && webSpeechSessionRef.current) {
      webSpeechSessionRef.current.stop();
      return;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    } else {
      stopStream();
      setVoiceState("idle");
      setVoiceSource("server");
    }
  }

  async function startRecording() {
    if (isBusy || isConfirmingPrefetch || voiceState !== "idle") return;
    dismissTextInputs();
    onUserInputStart?.();
    cancelPrefetch();
    clearMockPreviewTimers();
    abortVoiceStream();
    setVoiceError(null);
    setInterimTranscript("");
    setVoiceSource("server");
    cancelNextTranscribeRef.current = false;

    const isMockMode = IS_MOCK_MODE;

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== "function" ||
      typeof MediaRecorder === "undefined"
    ) {
      if (isMockMode) {
        await sendAudioToTranscribe(new Blob([], { type: "audio/webm" }), {
          simulateStreamPartials: true,
        });
        return;
      }
      setVoiceError({
        title: "Trình duyệt chưa hỗ trợ ghi âm",
        detail: webSpeechAvailable
          ? "Bạn có thể nghe trực tiếp trên trình duyệt hoặc gõ yêu cầu ở ô bên dưới nhé."
          : "Trình duyệt không hỗ trợ ghi âm. Bạn gõ yêu cầu ở ô bên dưới nhé.",
        offerBrowserFallback: webSpeechAvailable,
      });
      return;
    }

    const sessionReqId = ++transcribeReqIdRef.current;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (transcribeReqIdRef.current !== sessionReqId) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }

      streamRef.current = stream;
      chunksRef.current = [];
      startAudioAnalysis(stream);

      const preferredType = pickRecordingMimeType();
      const recorder = preferredType
        ? new MediaRecorder(stream, { mimeType: preferredType })
        : new MediaRecorder(stream);
      const effectiveMimeType = recorder.mimeType || preferredType;

      let activeStreamSession: VoiceStreamSession | null = null;
      let streamSettledWithResultOrError = false;

      if (!isMockMode && isVoiceStreamSupported(effectiveMimeType)) {
        const started = startVoiceStream(effectiveMimeType, {
          onPartial: (partialText) => {
            if (transcribeReqIdRef.current !== sessionReqId) return;
            setInterimTranscript(partialText);
          },
          onFinal: (finalText) => {
            if (transcribeReqIdRef.current !== sessionReqId) return;
            streamSettledWithResultOrError = true;
            voiceStreamRef.current = null;
            fallbackBlobRef.current = null;
            stopServerRecorderImmediately();
            setInterimTranscript("");
            setVoiceState("idle");
            setVoiceSource("server");
            setRecordSeconds(0);
            if (finalText.trim()) {
              acceptVoiceTranscript(finalText);
            } else {
              setVoiceError({
                title: "Chưa nghe rõ câu nói",
                detail: "Bạn thử chạm lại để nói hoặc gõ yêu cầu ở ô bên dưới nhé.",
                offerBrowserFallback: webSpeechAvailable,
              });
            }
          },
          onServerError: (detail) => {
            if (transcribeReqIdRef.current !== sessionReqId) return;
            streamSettledWithResultOrError = true;
            voiceStreamRef.current = null;
            fallbackBlobRef.current = null;
            stopServerRecorderImmediately();
            setInterimTranscript("");
            setVoiceState("idle");
            setVoiceSource("server");
            setRecordSeconds(0);
            setVoiceError(formatStreamServerError(detail, webSpeechAvailable));
          },
          onFallback: () => {
            if (transcribeReqIdRef.current !== sessionReqId) return;
            voiceStreamRef.current = null;
            setInterimTranscript("");
            const pendingBlob = fallbackBlobRef.current;
            if (pendingBlob) {
              fallbackBlobRef.current = null;
              void sendAudioToTranscribe(pendingBlob);
            }
          },
        });
        if (started) {
          activeStreamSession = started;
          voiceStreamRef.current = started;
          streamChunkQueueRef.current = Promise.resolve();
        }
      }

      recorder.ondataavailable = (ev) => {
        if (ev.data.size <= 0) return;
        chunksRef.current.push(ev.data);
        if (
          activeStreamSession &&
          voiceStreamRef.current === activeStreamSession &&
          !cancelNextTranscribeRef.current
        ) {
          const chunkBlob = ev.data;
          const targetSession = activeStreamSession;
          streamChunkQueueRef.current = streamChunkQueueRef.current.then(async () => {
            if (
              transcribeReqIdRef.current !== sessionReqId ||
              voiceStreamRef.current !== targetSession ||
              cancelNextTranscribeRef.current
            ) {
              return;
            }
            try {
              const buffer = await chunkBlob.arrayBuffer();
              if (
                transcribeReqIdRef.current !== sessionReqId ||
                voiceStreamRef.current !== targetSession ||
                cancelNextTranscribeRef.current
              ) {
                return;
              }
              targetSession.sendChunk(buffer);
            } catch {
              // Giữ nguyên chunksRef để fallback qua POST /shop/transcribe nếu đọc chunk lỗi
            }
          });
        }
      };

      recorder.onstop = () => {
        stopStream();
        clearMockPreviewTimers();
        const wasCancelled = cancelNextTranscribeRef.current;
        cancelNextTranscribeRef.current = false;
        const blob = new Blob(chunksRef.current, { type: effectiveMimeType || "audio/webm" });
        chunksRef.current = [];

        if (
          wasCancelled ||
          streamSettledWithResultOrError ||
          transcribeReqIdRef.current !== sessionReqId
        ) {
          if (activeStreamSession && voiceStreamRef.current === activeStreamSession) {
            abortVoiceStream();
          }
          if (transcribeReqIdRef.current === sessionReqId) {
            setVoiceState("idle");
            setRecordSeconds(0);
            setInterimTranscript("");
          }
          return;
        }

        if (
          activeStreamSession &&
          voiceStreamRef.current === activeStreamSession &&
          activeStreamSession.isActive()
        ) {
          if (blob.size === 0) {
            abortVoiceStream();
            void sendAudioToTranscribe(blob);
            return;
          }
          fallbackBlobRef.current = blob;
          setVoiceState("transcribing");
          const targetSession = activeStreamSession;
          void streamChunkQueueRef.current.then(() => {
            if (
              transcribeReqIdRef.current !== sessionReqId ||
              voiceStreamRef.current !== targetSession ||
              streamSettledWithResultOrError
            ) {
              return;
            }
            if (targetSession.isActive()) {
              targetSession.stop();
            } else {
              const pendingBlob = fallbackBlobRef.current;
              fallbackBlobRef.current = null;
              if (pendingBlob) {
                void sendAudioToTranscribe(pendingBlob);
              }
            }
          });
          return;
        }

        if (isMockMode) {
          setInterimTranscript(MOCK_STREAM_PARTIALS[1]);
        }
        void sendAudioToTranscribe(blob);
      };

      recorderRef.current = recorder;
      if (activeStreamSession) {
        recorder.start(VOICE_STREAM_TIMESLICE_MS);
      } else {
        recorder.start();
      }
      setVoiceState("recording");
      if (isMockMode) {
        scheduleMockPartials(sessionReqId, [650, 1400]);
      }
      startRecordCountdown(() => {
        stopRecording();
      });
    } catch {
      abortVoiceStream();
      stopStream();
      if (isMockMode) {
        await sendAudioToTranscribe(new Blob([], { type: "audio/webm" }), {
          simulateStreamPartials: true,
        });
        return;
      }
      setVoiceError({
        title: "Không truy cập được micro",
        detail: "Bạn cấp quyền micro cho trình duyệt hoặc gõ yêu cầu ở ô bên dưới nhé.",
        offerBrowserFallback: webSpeechAvailable,
      });
    }
  }

  function switchToTyping() {
    setIsEditingTranscript(false);
    if (voiceState !== "idle") {
      cancelActiveVoice();
    }
    if (focusTimerRef.current) {
      clearTimeout(focusTimerRef.current);
    }
    focusTimerRef.current = setTimeout(() => {
      focusTimerRef.current = null;
      const input = typedInputRef.current;
      if (!input) return;
      input.focus();
      const prefersReducedMotion =
        typeof window !== "undefined" &&
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      input.scrollIntoView({
        behavior: prefersReducedMotion ? "auto" : "smooth",
        block: "nearest",
      });
    }, 50);
  }

  function handleMicPointerDown() {
    if (isBusy || isConfirmingPrefetch || voiceState === "transcribing") return;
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
    if (isBusy || isConfirmingPrefetch || voiceState === "transcribing") return;
    if (voiceState === "recording") {
      stopRecording();
    } else {
      void startRecording();
    }
  }

  function handleTranscriptChange(nextValue: string) {
    // Người dùng sửa chữ trước khi bấm "Dùng câu này" → huỷ ngay prefetch cũ, không dùng cache cũ.
    cancelPrefetch();
    setTranscript(nextValue);
  }

  async function handleUseTranscript() {
    const clean = transcript.trim();
    if (!clean || isBusy || isConfirmingPrefetch) return;
    setIsEditingTranscript(false);

    if (prefetchState.status === "ready" && prefetchState.text === clean) {
      const prefetched = prefetchState.response;
      cancelPrefetch();
      onSubmitText(clean, prefetched);
      return;
    }

    const inflight = prefetchPromiseRef.current;
    if (prefetchState.status === "loading" && inflight && inflight.text === clean) {
      const seq = ++confirmSeqRef.current;
      setIsConfirmingPrefetch(true);
      const resolved = await inflight.promise;
      if (confirmSeqRef.current !== seq) {
        return;
      }
      cancelPrefetch();
      onSubmitText(clean, resolved ?? undefined);
      return;
    }

    cancelPrefetch();
    onSubmitText(clean);
  }

  function handleTranscriptKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.nativeEvent.isComposing) return;
    if (e.key === "Escape") {
      e.preventDefault();
      setIsEditingTranscript(false);
      return;
    }
    if (e.key === "Enter" && (!e.shiftKey || e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void handleUseTranscript();
    }
  }

  function handleTypedSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const clean = typedText.trim();
    if (!clean || isBusy || isConfirmingPrefetch) return;
    cancelPrefetch();
    setVoiceError(null);
    setTranscript(clean);
    setIsEditingTranscript(false);
    setTypedText("");
    onSubmitText(clean);
  }

  const demoSuggestion = hasIntent
    ? "Đổi sang xanh nhạt, giữ mọi thứ khác."
    : "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.";

  const effectiveBusy = isBusy || isConfirmingPrefetch;
  const isRecording = voiceState === "recording";
  const isTranscribing = voiceState === "transcribing";
  const isFullScreenVoice = isRecording || isTranscribing;
  const isBrowserListening = isRecording && voiceSource === "browser";
  const hasCompletedTurn = Boolean(transcript) || hasIntent;
  const cleanTranscript = transcript.trim();
  const isPrefetchReady =
    !isEditingTranscript &&
    prefetchState.status === "ready" &&
    prefetchState.text === cleanTranscript;
  const isPrefetchLoading =
    !isEditingTranscript &&
    prefetchState.status === "loading" &&
    prefetchState.text === cleanTranscript;

  const orbState: VoiceOrbState = isRecording
    ? "listening"
    : isTranscribing || effectiveBusy
      ? "processing"
      : hasCompletedTurn
        ? "done"
        : "idle";

  return (
    <>
      <HandsFreeVoice
        enabled={handsFreeActive}
        isBusy={isBusy}
        speaking={speaking}
        currentIntent={currentIntent ?? null}
        getContextVersion={getVoiceContextVersion}
        onEnable={() => {
          cancelActiveVoice();
          cancelPrefetch();
          onUserInputStart?.();
          setHandsFreeActive(true);
        }}
        onExit={() => { setHandsFreeActive(false); onVoiceSessionEnd?.(); }}
        onTyping={switchToTyping}
        onSubmitText={onSubmitText}
        onUserInputStart={onUserInputStart}
        onTranscript={(text) => {
          setTranscript(text);
          setIsEditingTranscript(false);
          setVoiceError(null);
        }}
      />
      {!handsFreeActive ? <>
      {/* Chế độ voice toàn màn hình kiểu ChatGPT khi đang nghe / đang chuyển giọng nói */}
      {isFullScreenVoice ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Chế độ giọng nói SaleAI"
          className="pb-safe fixed inset-0 z-40 flex flex-col items-center justify-between overflow-y-auto overscroll-contain bg-gradient-to-b from-teal-50 via-white to-teal-100/80 px-6 pt-8"
        >
          <div className="flex flex-col items-center gap-2 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-100 px-3 py-1 text-xs font-bold text-teal-800">
              {isBrowserListening ? "Nghe trực tiếp trên trình duyệt" : "SaleAI Voice"}
            </span>
            <SaleMascot mood={isRecording ? "listening" : "thinking"} size="sm" />
          </div>

          <div className="flex w-full max-w-sm flex-col items-center text-center">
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
              className="mt-8 text-lg font-bold text-teal-900"
            >
              {isBrowserListening
                ? `Đang nghe trực tiếp… ${recordSeconds}s`
                : isRecording
                  ? `Đang nghe… ${recordSeconds}s`
                  : "Đang chuyển giọng nói thành chữ…"}
            </p>
            <p className="mt-1.5 text-sm text-slate-600">
              {isBrowserListening
                ? "Nói xong hoặc chạm hình cầu để giữ câu và kiểm tra lại"
                : isRecording
                  ? "Chạm vào hình cầu hoặc thả tay để dừng"
                  : "Đợi một chút nhé…"}
            </p>

            {interimTranscript ? (
              <p
                aria-live="polite"
                className="voice-pill-in mt-4 max-h-24 w-full overflow-y-auto break-words rounded-2xl border border-teal-200 bg-white/90 px-4 py-2.5 text-sm font-medium leading-relaxed text-slate-900 shadow-sm"
              >
                “{interimTranscript}”
              </p>
            ) : null}

            {isBrowserListening ? (
              <p className="mt-3 max-w-xs text-[11px] leading-snug text-slate-500">
                {WEB_SPEECH_PRIVACY_NOTE}
              </p>
            ) : null}
          </div>

          <div className="flex w-full max-w-xs flex-col gap-2.5 pb-4">
            {isRecording ? (
              <button
                type="button"
                onClick={stopRecording}
                className="inline-flex min-h-[48px] w-full items-center justify-center rounded-2xl bg-teal-700 px-5 py-3 text-base font-bold text-white shadow-md transition hover:bg-teal-800 active:scale-[0.99] motion-reduce:transition-none motion-reduce:active:scale-100"
              >
                {isBrowserListening ? "Dừng & kiểm tra câu" : "Dừng & xử lý"}
              </button>
            ) : null}

            {webSpeechAvailable && voiceSource === "server" ? (
              <button
                type="button"
                onClick={startBrowserSpeech}
                className="inline-flex min-h-[44px] w-full items-center justify-center rounded-2xl border border-teal-300 bg-teal-50/95 px-4 py-2.5 text-sm font-semibold text-teal-900 transition hover:bg-teal-100 motion-reduce:transition-none"
              >
                Nghe trực tiếp trên trình duyệt
              </button>
            ) : null}

            <button
              type="button"
              onClick={switchToTyping}
              className="inline-flex min-h-[44px] w-full items-center justify-center rounded-2xl border border-teal-200 bg-white/90 px-4 py-2.5 text-sm font-semibold text-teal-900 transition hover:bg-teal-50 motion-reduce:transition-none"
            >
              Chuyển sang gõ chữ
            </button>
          </div>
        </div>
      ) : null}

      <section className="rounded-2xl border border-teal-100 bg-white p-4 shadow-sm transition-all duration-300 motion-reduce:transition-none">
        {orbState === "done" ? (
          /* Trạng thái done: orb thu nhỏ, nhường chỗ cho transcript và chip điều kiện */
          <div className="flex items-center gap-3.5">
            <VoiceOrb
              state="done"
              audioLevel={0}
              disabled={effectiveBusy}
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
                disabled={effectiveBusy || isTranscribing}
                onPointerDown={handleMicPointerDown}
                onPointerUp={handleMicPointerUp}
                onClick={handleMicClick}
              />
            </div>

            <div className="flex flex-wrap items-center justify-center gap-2">
              <button
                type="button"
                onClick={switchToTyping}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-4 py-2 text-sm font-semibold text-teal-800 transition hover:bg-teal-100"
              >
                <span>Gõ yêu cầu thay thế</span>
              </button>
              {webSpeechAvailable ? (
                <button
                  type="button"
                  onClick={startBrowserSpeech}
                  disabled={effectiveBusy}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                >
                  <span>Nghe trực tiếp trên trình duyệt</span>
                </button>
              ) : null}
            </div>
          </div>
        )}

        {voiceError ? (
          <div
            role="alert"
            className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-sm text-amber-950"
          >
            <p className="font-bold text-amber-950">{voiceError.title}</p>
            <p className="mt-0.5 leading-relaxed text-amber-900">{voiceError.detail}</p>

            <div className="mt-2.5 flex flex-wrap gap-2">
              {voiceError.offerBrowserFallback && webSpeechAvailable ? (
                <button
                  type="button"
                  onClick={startBrowserSpeech}
                  disabled={effectiveBusy}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl bg-teal-700 px-3.5 py-2 text-xs font-bold text-white shadow-sm transition hover:bg-teal-800 disabled:opacity-50"
                >
                  Nghe trực tiếp trên trình duyệt
                </button>
              ) : null}
              <button
                type="button"
                onClick={switchToTyping}
                className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-xs font-semibold text-amber-950 transition hover:bg-amber-100/60"
              >
                Gõ yêu cầu
              </button>
            </div>

            {voiceError.offerBrowserFallback && webSpeechAvailable ? (
              <p className="mt-2 text-[11px] leading-snug text-amber-800">
                {WEB_SPEECH_PRIVACY_NOTE}
              </p>
            ) : null}
          </div>
        ) : null}

        {/* Transcript ngay dưới orb, chạm để sửa, nút Dùng câu này */}
        {transcript ? (
          <div className="mt-4 rounded-xl border border-teal-200 bg-teal-50/50 p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-teal-800">
                  Lời bạn nói
                </span>
                {isPrefetchReady ? (
                  <span className="voice-pill-in inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 ring-1 ring-inset ring-emerald-200">
                    <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    Đã hiểu sẵn
                  </span>
                ) : isPrefetchLoading ? (
                  <span className="text-[11px] font-medium text-teal-700/80">
                    Đang hiểu sẵn…
                  </span>
                ) : null}
              </div>

              {!isEditingTranscript ? (
                <button
                  type="button"
                  disabled={effectiveBusy}
                  onClick={() => setIsEditingTranscript(true)}
                  className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg px-2.5 text-xs font-semibold text-teal-700 transition hover:bg-teal-100 motion-reduce:transition-none disabled:opacity-50"
                >
                  Chạm để sửa
                </button>
              ) : null}
            </div>

            {isEditingTranscript ? (
              <div>
                <textarea
                  ref={transcriptInputRef}
                  value={transcript}
                  onChange={(e) => handleTranscriptChange(e.target.value)}
                  onKeyDown={handleTranscriptKeyDown}
                  rows={2}
                  aria-label="Chỉnh sửa nội dung vừa nói"
                  className="mt-1.5 w-full rounded-xl border border-teal-300 bg-white px-3 py-2 text-base text-slate-900 focus:border-teal-600 focus:outline-none"
                />
                <p className="mt-1 text-[11px] text-slate-500">
                  Nhấn Enter để tìm ngay · Shift+Enter xuống dòng
                </p>
              </div>
            ) : (
              <button
                type="button"
                disabled={effectiveBusy}
                onClick={() => setIsEditingTranscript(true)}
                className="mt-1 block min-h-[44px] w-full break-words rounded-lg px-1 py-1.5 text-left text-base font-medium leading-relaxed text-slate-900 hover:bg-white/60 disabled:opacity-60"
              >
                “{transcript}”
              </button>
            )}

            <div className="mt-2.5 flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleUseTranscript()}
                disabled={effectiveBusy || !cleanTranscript}
                className="inline-flex min-h-[44px] flex-1 items-center justify-center rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 motion-reduce:transition-none disabled:cursor-not-allowed disabled:opacity-50"
              >
                {effectiveBusy ? "Đang phân tích…" : "Dùng câu này"}
              </button>
              <button
                type="button"
                onClick={() => {
                  cancelPrefetch();
                  setTranscript("");
                  setIsEditingTranscript(false);
                }}
                disabled={effectiveBusy}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 motion-reduce:transition-none"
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
            <p>{getClarificationQuestion(needsClarification, IS_MOCK_MODE)}</p>
            {needsClarification.includes("category") ? (
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {CATEGORY_SAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    disabled={effectiveBusy}
                    onClick={() => {
                      cancelPrefetch();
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
                if (voiceError) setVoiceError(null);
                setTypedText(e.target.value);
              }}
              disabled={effectiveBusy}
              placeholder={
                hasIntent
                  ? "Gõ điều muốn đổi (vd: Đổi sang xanh nhạt)…"
                  : "Hoặc gõ yêu cầu (vd: Áo sơ mi dưới 500k)…"
              }
              className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-base text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              disabled={effectiveBusy || !typedText.trim()}
              className="inline-flex min-h-[44px] min-w-[56px] shrink-0 items-center justify-center rounded-xl bg-teal-700 px-4 text-sm font-bold text-white transition hover:bg-teal-800 active:bg-teal-900 motion-reduce:transition-none disabled:cursor-not-allowed disabled:opacity-50"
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
            disabled={effectiveBusy}
            onClick={() => {
              onUserInputStart?.();
              setTranscript(demoSuggestion);
              setIsEditingTranscript(false);
              setVoiceError(null);
              startSpeculativePrefetch(demoSuggestion);
            }}
            className="min-h-[44px] rounded-full border border-teal-200 bg-teal-50/70 px-3.5 py-2 text-left text-xs font-medium text-teal-800 transition hover:bg-teal-100 disabled:opacity-50"
          >
            “{demoSuggestion}”
          </button>
        </div>
      </section>
      </> : null}
    </>
  );
}
