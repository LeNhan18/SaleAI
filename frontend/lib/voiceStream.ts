"use client";

import { getTranscribeStreamUrl, type TranscribeStreamMessage } from "./api";

export const MAX_VOICE_STREAM_BYTES = 10 * 1024 * 1024;
export const VOICE_STREAM_TIMESLICE_MS = 900;

export const PREFERRED_RECORDING_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
] as const;

const OPEN_TIMEOUT_MS = 5000;
const FINAL_TIMEOUT_MS = 15000;
const AUDIO_TOO_LARGE_DETAIL = "Âm thanh không quá 10MB.";

export type VoiceStreamFallbackReason =
  | "unsupported"
  | "connect_error"
  | "open_timeout"
  | "closed_early"
  | "final_timeout";

export type VoiceStreamCallbacks = {
  onOpen?: () => void;
  onPartial: (text: string) => void;
  onFinal: (text: string, durationMs: number) => void;
  onServerError: (detail: string) => void;
  onFallback: (reason: VoiceStreamFallbackReason) => void;
};

export type VoiceStreamSession = {
  sendChunk: (chunk: ArrayBuffer) => boolean;
  stop: () => void;
  abort: () => void;
  isActive: () => boolean;
};

export function pickRecordingMimeType(): string {
  if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
    return "";
  }
  for (const candidate of PREFERRED_RECORDING_MIME_TYPES) {
    try {
      if (MediaRecorder.isTypeSupported(candidate)) {
        return candidate;
      }
    } catch {
      // Bỏ qua nếu trình duyệt ném lỗi với định dạng không nhận ra
    }
  }
  return "";
}

export function isStreamableAudioMimeType(mimeType: string): boolean {
  const base = mimeType.split(";")[0]?.trim().toLowerCase() ?? "";
  return base === "audio/webm" || base === "audio/ogg";
}

export function isVoiceStreamSupported(mimeType: string): boolean {
  if (typeof WebSocket === "undefined") return false;
  if (!isStreamableAudioMimeType(mimeType)) return false;
  return getTranscribeStreamUrl() !== null;
}

function parseStreamMessage(raw: unknown): TranscribeStreamMessage | null {
  if (typeof raw !== "string") return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || !("type" in parsed)) {
    return null;
  }
  const record = parsed as Record<string, unknown>;
  if (record.type === "partial" && typeof record.text === "string") {
    return { type: "partial", text: record.text };
  }
  if (
    record.type === "final" &&
    typeof record.text === "string" &&
    typeof record.duration_ms === "number" &&
    Number.isFinite(record.duration_ms)
  ) {
    return { type: "final", text: record.text, duration_ms: record.duration_ms };
  }
  if (record.type === "error" && typeof record.detail === "string") {
    return { type: "error", detail: record.detail };
  }
  return null;
}

export function startVoiceStream(
  mimeType: string,
  callbacks: VoiceStreamCallbacks,
): VoiceStreamSession | null {
  if (!isVoiceStreamSupported(mimeType)) {
    return null;
  }
  const url = getTranscribeStreamUrl();
  if (!url) {
    return null;
  }

  let ws: WebSocket;
  try {
    ws = new WebSocket(url);
  } catch {
    return null;
  }

  let settled = false;
  let aborted = false;
  let stopRequested = false;
  let stopSent = false;
  let totalBytes = 0;
  const pendingChunks: ArrayBuffer[] = [];
  let openTimer: ReturnType<typeof setTimeout> | null = null;
  let finalTimer: ReturnType<typeof setTimeout> | null = null;

  const clearTimers = () => {
    if (openTimer !== null) {
      clearTimeout(openTimer);
      openTimer = null;
    }
    if (finalTimer !== null) {
      clearTimeout(finalTimer);
      finalTimer = null;
    }
  };

  const closeSocketCleanly = () => {
    ws.onmessage = null;
    ws.onerror = null;
    ws.onclose = null;

    if (ws.readyState === WebSocket.OPEN) {
      ws.onopen = null;
      try {
        ws.close(1000);
      } catch {
        // Bỏ qua nếu socket đã đóng
      }
      return;
    }

    if (ws.readyState === WebSocket.CONNECTING) {
      ws.onopen = () => {
        ws.onopen = null;
        try {
          ws.close(1000);
        } catch {
          // Bỏ qua nếu socket đã đóng
        }
      };
      return;
    }

    ws.onopen = null;
  };

  const triggerFallback = (reason: VoiceStreamFallbackReason) => {
    if (settled || aborted) return;
    settled = true;
    pendingChunks.length = 0;
    clearTimers();
    closeSocketCleanly();
    callbacks.onFallback(reason);
  };

  const triggerServerError = (detail: string) => {
    if (settled || aborted) return;
    settled = true;
    pendingChunks.length = 0;
    clearTimers();
    closeSocketCleanly();
    callbacks.onServerError(detail);
  };

  const startFinalTimer = () => {
    if (finalTimer !== null || settled || aborted) return;
    finalTimer = setTimeout(() => {
      finalTimer = null;
      triggerFallback("final_timeout");
    }, FINAL_TIMEOUT_MS);
  };

  const flushPending = () => {
    if (settled || aborted || ws.readyState !== WebSocket.OPEN) return;

    while (pendingChunks.length > 0) {
      const next = pendingChunks.shift();
      if (!next) continue;
      try {
        ws.send(next);
      } catch {
        triggerFallback("connect_error");
        return;
      }
    }

    if (stopRequested && !stopSent) {
      stopSent = true;
      try {
        ws.send(JSON.stringify({ type: "stop" }));
      } catch {
        triggerFallback("connect_error");
        return;
      }
      startFinalTimer();
    }
  };

  openTimer = setTimeout(() => {
    openTimer = null;
    if (ws.readyState === WebSocket.CONNECTING) {
      triggerFallback("open_timeout");
    }
  }, OPEN_TIMEOUT_MS);

  ws.onopen = () => {
    if (openTimer !== null) {
      clearTimeout(openTimer);
      openTimer = null;
    }
    if (settled || aborted) {
      closeSocketCleanly();
      return;
    }
    callbacks.onOpen?.();
    flushPending();
  };

  ws.onmessage = (event: MessageEvent) => {
    if (settled || aborted) return;
    const message = parseStreamMessage(event.data);
    if (!message) return;

    if (message.type === "partial") {
      const clean = message.text.trim();
      if (clean) {
        callbacks.onPartial(clean);
      }
      return;
    }

    if (message.type === "final") {
      settled = true;
      pendingChunks.length = 0;
      clearTimers();
      closeSocketCleanly();
      callbacks.onFinal(message.text, message.duration_ms);
      return;
    }

    triggerServerError(message.detail);
  };

  ws.onerror = () => {
    triggerFallback("connect_error");
  };

  ws.onclose = () => {
    if (settled || aborted) return;
    triggerFallback("closed_early");
  };

  return {
    sendChunk(chunk: ArrayBuffer): boolean {
      if (settled || aborted || stopRequested) return false;
      if (chunk.byteLength === 0) return true;
      if (totalBytes + chunk.byteLength > MAX_VOICE_STREAM_BYTES) {
        triggerServerError(AUDIO_TOO_LARGE_DETAIL);
        return false;
      }
      totalBytes += chunk.byteLength;

      if (ws.readyState === WebSocket.OPEN && pendingChunks.length === 0) {
        try {
          ws.send(chunk);
          return true;
        } catch {
          triggerFallback("connect_error");
          return false;
        }
      }

      if (ws.readyState === WebSocket.CONNECTING || ws.readyState === WebSocket.OPEN) {
        pendingChunks.push(chunk);
        if (ws.readyState === WebSocket.OPEN) {
          flushPending();
        }
        return true;
      }

      triggerFallback("closed_early");
      return false;
    },

    stop() {
      if (settled || aborted || stopRequested) return;
      stopRequested = true;

      if (ws.readyState === WebSocket.OPEN) {
        flushPending();
        return;
      }

      if (ws.readyState === WebSocket.CONNECTING) {
        startFinalTimer();
        return;
      }

      triggerFallback("closed_early");
    },

    abort() {
      if (aborted) return;
      aborted = true;
      settled = true;
      pendingChunks.length = 0;
      clearTimers();
      closeSocketCleanly();
    },

    isActive() {
      return !settled && !aborted;
    },
  };
}
