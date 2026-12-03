"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError, IS_MOCK_MODE, getAnonId, parseIntent, transcribe,
  type IntentResponse, type ShoppingIntent,
} from "@/lib/api";
import { advanceVoiceActivity, initialVoiceActivity, type VoiceActivity } from "@/lib/voiceActivity";
import { guardVoiceResult, voiceContextIsCurrent, type VoiceTurnContext } from "@/lib/voiceTurn";
import {
  VOICE_STREAM_TIMESLICE_MS, isVoiceStreamSupported, pickRecordingMimeType, startVoiceStream,
  type VoiceStreamSession,
} from "@/lib/voiceStream";
import { VoiceOrb } from "./VoiceOrb";

type Phase = "starting" | "listening" | "transcribing" | "processing" | "waiting" | "error";
type Turn = {
  recorder: MediaRecorder;
  blobs: Blob[];
  stream: VoiceStreamSession | null;
  queue: Promise<void>;
  speech: boolean;
  handled: boolean;
  finishing: boolean;
  vad: VoiceActivity;
  controller: AbortController;
  bytes: number;
  context: VoiceTurnContext;
  timers: Array<ReturnType<typeof setTimeout>>;
};

export type HandsFreeVoiceProps = {
  enabled: boolean;
  isBusy: boolean;
  speaking: boolean;
  currentIntent: ShoppingIntent | null;
  getContextVersion?: () => number;
  onEnable: () => void;
  onExit: () => void;
  onTyping: () => void;
  onSubmitText: (text: string, prefetched?: IntentResponse) => void | Promise<void | boolean>;
  onUserInputStart?: () => void;
  onTranscript?: (text: string) => void;
};

export function HandsFreeVoice(props: HandsFreeVoiceProps) {
  const latest = useRef(props);
  latest.current = props;
  const cleanupRef = useRef<(() => void) | null>(null);
  const suspendRef = useRef<(() => void) | null>(null);
  const [phase, setPhase] = useState<Phase>("starting");
  const [level, setLevel] = useState(0);
  const [partial, setPartial] = useState("");
  const [lastText, setLastText] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!props.enabled) return;
    let cancelled = false;
    let stream: MediaStream | null = null;
    let context: AudioContext | null = null;
    let current: Turn | null = null;
    let frame: number | null = null;
    let rearmTimer: ReturnType<typeof setTimeout> | null = null;
    let sessionPhase: Phase = "starting";

    function show(next: Phase) {
      sessionPhase = next;
      if (!cancelled) setPhase(next);
    }
    function pauseMic() {
      stream?.getAudioTracks().forEach((track) => { track.enabled = false; });
    }
    function releaseRecorder(turn: Turn) {
      turn.timers.forEach(clearTimeout);
      turn.timers = [];
      turn.recorder.ondataavailable = null;
      turn.recorder.onstop = null;
      turn.recorder.onerror = null;
      if (turn.recorder.state !== "inactive") {
        try { turn.recorder.stop(); } catch { /* Recorder đã kết thúc. */ }
      }
      turn.stream?.abort();
      turn.stream = null;
      turn.blobs = [];
    }
    function cleanup() {
      cancelled = true;
      if (frame !== null) cancelAnimationFrame(frame);
      if (rearmTimer !== null) clearTimeout(rearmTimer);
      if (current) {
        current.controller.abort();
        releaseRecorder(current);
        current = null;
      }
      stream?.getTracks().forEach((track) => track.stop());
      stream = null;
      if (context) void context.close().catch(() => {});
      context = null;
    }
    cleanupRef.current = cleanup;
    setError(null);
    setPartial("");
    setLevel(0);
    setPhase("starting");

    function fail(message: string) {
      if (cancelled) return;
      cleanup();
      setPartial("");
      setLevel(0);
      setError(message);
      setPhase("error");
    }
    function valid(turn: Turn) {
      return !cancelled && current === turn && !turn.controller.signal.aborted;
    }
    function readContext(): VoiceTurnContext {
      return {
        version: latest.current.getContextVersion?.() ?? 0,
        intent: latest.current.currentIntent,
        busy: latest.current.isBusy,
        speaking: latest.current.speaking,
      };
    }
    function rearm() {
      const started = performance.now();
      let quietSince: number | null = null;
      const check = () => {
        if (cancelled) return;
        const now = performance.now();
        if (now - started > 60000) {
          fail("Phiên đang chờ quá lâu. Bạn mở lại hội thoại hoặc chuyển sang gõ nhé.");
          return;
        }
        if (latest.current.isBusy || latest.current.speaking) quietSince = null;
        else {
          quietSince ??= now;
          if (now - quietSince >= 300) { beginTurn(); return; }
        }
        rearmTimer = setTimeout(check, 100);
      };
      rearmTimer = setTimeout(check, 100);
    }
    function discardTurn(turn: Turn) {
      if (!valid(turn)) return;
      turn.controller.abort();
      releaseRecorder(turn);
      current = null;
      pauseMic();
      setPartial("");
      show("waiting");
      // Không gọi onExit/onVoiceSessionEnd: thao tác mới của workspace phải tiếp tục.
      rearm();
    }
    async function finishText(turn: Turn, text: string) {
      if (!valid(turn) || turn.handled) return;
      if (!voiceContextIsCurrent(turn.context, readContext())) { discardTurn(turn); return; }
      turn.handled = true;
      const clean = text.trim();
      if (!clean) { fail("Chưa nghe rõ câu nói. Bạn mở lại hội thoại hoặc gõ yêu cầu nhé."); return; }
      releaseRecorder(turn);
      pauseMic();
      setPartial("");
      setLastText(clean);
      latest.current.onTranscript?.(clean);
      show("processing");
      try {
        // Một lượt parse, truyền kết quả đã có vào workspace để không gọi LLM lần nữa.
        const parsed = await guardVoiceResult(
          parseIntent(clean, latest.current.currentIntent, getAnonId() || null, turn.controller.signal),
          turn.context, readContext,
        );
        if (!valid(turn)) return;
        if (!parsed) { discardTurn(turn); return; }
        const accepted = await latest.current.onSubmitText(clean, parsed);
        // Từ đây busy/version của chính submit này đã đổi; chỉ kiểm việc hủy phiên.
        if (!valid(turn)) return;
        if (accepted === false) { fail("Chưa xử lý được yêu cầu. Bạn xem thông báo hoặc chuyển sang gõ nhé."); return; }
        current = null;
        show("waiting");
        rearm();
      } catch (cause) {
        if (!valid(turn)) return;
        fail(cause instanceof ApiError ? cause.message : "Chưa kết nối được. Bạn mở lại hội thoại hoặc chuyển sang gõ nhé.");
      }
    }
    function queueChunk(turn: Turn, blob: Blob) {
      turn.queue = turn.queue.then(async () => {
        if (!valid(turn) || turn.handled || !turn.stream) return;
        const data = await blob.arrayBuffer();
        if (!valid(turn) || turn.handled || !turn.stream) return;
        if (!turn.stream.sendChunk(data)) throw new Error("stream-unavailable");
      }).catch(() => {
        if (valid(turn)) fail("Kết nối giọng nói bị gián đoạn. Bạn mở lại hội thoại nhé.");
      });
    }
    function openStream(turn: Turn) {
      const mime = turn.recorder.mimeType;
      if (IS_MOCK_MODE || !isVoiceStreamSupported(mime)) return;
      turn.stream = startVoiceStream(mime, {
        onPartial: (text) => { if (valid(turn) && !turn.handled) setPartial(text); },
        onFinal: (text) => { void finishText(turn, text); },
        onServerError: (detail) => { if (valid(turn)) fail(detail); },
        onFallback: () => { if (valid(turn)) fail("Chưa kết nối được giọng nói trực tiếp. Bạn mở lại hội thoại hoặc dùng mic thường nhé."); },
      });
      if (turn.stream) for (const blob of turn.blobs) queueChunk(turn, blob);
    }
    function stopTurn(turn: Turn) {
      if (!valid(turn) || turn.finishing || turn.handled) return;
      turn.finishing = true;
      if (turn.speech) show("transcribing");
      if (turn.recorder.state !== "inactive") turn.recorder.stop();
    }
    function beginTurn() {
      if (cancelled || !stream) return;
      if (latest.current.isBusy || latest.current.speaking) { show("waiting"); rearm(); return; }
      if (current) { current.controller.abort(); releaseRecorder(current); }
      latest.current.onUserInputStart?.();
      stream.getAudioTracks().forEach((track) => { track.enabled = true; });
      const mime = pickRecordingMimeType();
      let recorder: MediaRecorder;
      try { recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream); }
      catch { fail("Trình duyệt chưa ghi được âm thanh. Bạn chuyển sang gõ nhé."); return; }
      const turn: Turn = {
        recorder, blobs: [], stream: null, queue: Promise.resolve(), speech: false, handled: false,
        finishing: false, vad: initialVoiceActivity(), controller: new AbortController(), timers: [], bytes: 0,
        context: readContext(),
      };
      current = turn;
      setPartial("");
      show("listening");
      recorder.ondataavailable = (event) => {
        if (!valid(turn) || turn.handled || event.data.size === 0) return;
        turn.bytes += event.data.size;
        if (turn.bytes > 10 * 1024 * 1024) {
          fail("Âm thanh không quá 10MB. Bạn mở lại hội thoại và nói ngắn hơn nhé."); return;
        }
        turn.blobs.push(event.data);
        if (turn.stream) queueChunk(turn, event.data);
      };
      recorder.onerror = () => { if (valid(turn)) fail("Micro bị gián đoạn. Bạn mở lại hội thoại nhé."); };
      recorder.onstop = () => {
        if (!valid(turn) || turn.handled) return;
        turn.timers.forEach(clearTimeout);
        turn.timers = [];
        if (!turn.speech) { beginTurn(); return; }
        pauseMic();
        const blob = new Blob(turn.blobs, { type: recorder.mimeType || "audio/webm" });
        turn.blobs = [];
        if (turn.stream) {
          void turn.queue.then(() => { if (valid(turn) && !turn.handled) turn.stream?.stop(); });
        } else {
          void transcribe(blob, turn.controller.signal).then(
            (result) => finishText(turn, result.transcript),
            (cause: unknown) => { if (valid(turn)) fail(cause instanceof ApiError ? cause.message : "Chưa chuyển được giọng nói. Bạn mở lại hội thoại nhé."); },
          );
        }
      };
      try { recorder.start(VOICE_STREAM_TIMESLICE_MS); }
      catch { fail("Trình duyệt chưa bắt đầu ghi âm được. Bạn chuyển sang gõ nhé."); return; }
      // Làm mới bản ghi im lặng trong RAM; không gửi silence-only tới STT/intent.
      const refreshSilence = () => {
        if (!valid(turn)) return;
        // Không cắt một âm tiết đang được xác nhận; giữ cả header của bản ghi.
        if (!turn.speech && turn.vad.candidateSince === null) stopTurn(turn);
        else if (!turn.speech) turn.timers.push(setTimeout(refreshSilence, 250));
      };
      turn.timers.push(setTimeout(refreshSilence, 10000));
      turn.timers.push(setTimeout(() => stopTurn(turn), 60000));
    }
    const suspend = () => {
      if (cancelled || sessionPhase !== "listening") return;
      if (current) {
        current.controller.abort();
        releaseRecorder(current);
        current = null;
      }
      pauseMic();
      setPartial("");
      show("waiting");
      rearm();
    };
    suspendRef.current = suspend;
    async function start() {
      try {
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined" || !window.AudioContext) {
          fail("Trình duyệt chưa hỗ trợ hội thoại tự động. Bạn dùng mic thường hoặc gõ nhé."); return;
        }
        const acquired = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        });
        if (cancelled) { acquired.getTracks().forEach((track) => track.stop()); return; }
        stream = acquired;
        context = new AudioContext();
        await context.resume();
        if (cancelled || !context) return;
        const analyser = context.createAnalyser();
        analyser.fftSize = 1024;
        analyser.smoothingTimeConstant = 0;
        context.createMediaStreamSource(stream).connect(analyser);
        const samples = new Uint8Array(analyser.fftSize);
        const tick = () => {
          if (cancelled) return;
          analyser.getByteTimeDomainData(samples);
          let square = 0;
          for (const sample of samples) square += ((sample - 128) / 128) ** 2;
          const rms = Math.sqrt(square / samples.length);
          setLevel(sessionPhase === "listening" ? Math.min(1, rms * 4) : 0);
          const turn = current;
          if (turn && sessionPhase === "listening" && !turn.finishing) {
            turn.vad = advanceVoiceActivity(turn.vad, rms, performance.now());
            if (turn.vad.speechSeen && !turn.speech) { turn.speech = true; openStream(turn); }
            if (turn.vad.ended) stopTurn(turn);
          }
          frame = requestAnimationFrame(tick);
        };
        beginTurn();
        frame = requestAnimationFrame(tick);
      } catch {
        fail("Không truy cập được micro. Bạn cấp quyền micro hoặc chuyển sang gõ nhé.");
      }
    }
    const exit = () => { cleanup(); latest.current.onExit(); };
    const visibility = () => { if (document.hidden) exit(); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") exit(); };
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("pagehide", exit);
    window.addEventListener("keydown", escape);
    void start();
    return () => {
      cleanup();
      if (cleanupRef.current === cleanup) cleanupRef.current = null;
      if (suspendRef.current === suspend) suspendRef.current = null;
      document.removeEventListener("visibilitychange", visibility);
      window.removeEventListener("pagehide", exit);
      window.removeEventListener("keydown", escape);
    };
  }, [props.enabled]);

  useEffect(() => {
    if (props.enabled && (props.isBusy || props.speaking)) suspendRef.current?.();
  }, [props.enabled, props.isBusy, props.speaking]);

  const stop = () => { cleanupRef.current?.(); props.onExit(); };
  if (!props.enabled) {
    return (
      <button type="button" onClick={props.onEnable} disabled={props.isBusy || props.speaking}
        className="mb-3 inline-flex min-h-[48px] w-full items-center justify-center rounded-2xl border border-teal-300 bg-teal-50 px-4 py-3 text-sm font-bold text-teal-900 transition hover:bg-teal-100 disabled:opacity-50">
        Bật hội thoại tự động
      </button>
    );
  }
  const status = phase === "listening" ? "Đang nghe bạn nói…"
    : phase === "starting" ? "Đang mở micro…"
      : phase === "transcribing" ? "Đang nhận câu vừa nói…"
        : phase === "processing" ? "Đang hiểu và kiểm tra yêu cầu…"
          : phase === "waiting" ? props.speaking ? "Đang đọc kết quả…" : "Chuẩn bị nghe câu tiếp theo…"
            : "Hội thoại đã dừng";
  return (
    <section aria-label="Hội thoại tự động" className="rounded-3xl border border-teal-200 bg-gradient-to-b from-teal-50 to-white px-5 py-5 text-center">
      <div className="flex items-center justify-between gap-3">
        <span className="text-sm font-bold text-teal-900">Hội thoại tự động</span>
        <button type="button" onClick={stop} className="min-h-[44px] rounded-xl border border-teal-300 bg-white px-4 text-sm font-bold text-teal-900">Dừng hội thoại</button>
      </div>
      <div aria-hidden="true" className="my-2 flex justify-center"><VoiceOrb state={phase === "listening" ? "listening" : phase === "error" ? "idle" : "processing"} audioLevel={level} disabled onPointerDown={() => {}} onPointerUp={() => {}} onClick={() => {}} /></div>
      <p role="status" aria-live="polite" className="text-base font-bold text-teal-900">{status}</p>
      <p className="mt-2 text-sm text-slate-600">Nói xong rồi ngưng một chút, SaleAI sẽ tự xử lý. Micro tạm nghỉ khi đang xử lý hoặc đọc kết quả.</p>
      {partial ? <p aria-live="polite" className="mt-3 rounded-2xl bg-white p-3 text-sm text-slate-900">{partial}</p> : null}
      {lastText ? <p className="mt-3 break-words text-sm text-slate-700">Câu vừa nhận: “{lastText}”</p> : null}
      {error ? <p role="alert" className="mt-3 text-sm font-semibold text-red-700">{error}</p> : null}
      <button type="button" onClick={() => { stop(); props.onTyping(); }} className="mt-3 min-h-[44px] rounded-xl px-4 text-sm font-semibold text-teal-800 underline">Chuyển sang gõ hoặc sửa yêu cầu</button>
    </section>
  );
}
