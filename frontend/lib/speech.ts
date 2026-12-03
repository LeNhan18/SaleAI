"use client";

import { useCallback, useEffect, useRef, useState } from "react";

function scoreViVoice(voice: SpeechSynthesisVoice): number {
  const lang = voice.lang.toLowerCase();
  if (!lang.startsWith("vi")) return -1;
  let score = 1;
  if (lang === "vi-vn" || lang === "vi_vn") score += 3;
  if (voice.localService) score += 2;
  if (voice.default) score += 1;
  return score;
}

function findViVoice(): SpeechSynthesisVoice | null {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return null;
  const voices = window.speechSynthesis.getVoices();
  let best: SpeechSynthesisVoice | null = null;
  let bestScore = -1;
  for (const voice of voices) {
    const score = scoreViVoice(voice);
    if (score > bestScore) {
      bestScore = score;
      best = voice;
    }
  }
  return best;
}

// Đọc to bằng giọng tiếng Việt của máy; không có speechSynthesis hoặc không có giọng vi → available = false.
export function useVietnameseSpeech() {
  const [available, setAvailable] = useState(false);
  const [speaking, setSpeaking] = useState(false);

  const speakTokenRef = useRef(0);
  const pendingTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const speechWatchdogRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Giữ tham chiếu utterance đang đọc để tránh trình duyệt thu gom rác sớm giữa chừng.
  const activeUtteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const mountedRef = useRef(true);

  const clearPendingTimer = useCallback(() => {
    if (pendingTimerRef.current !== null) {
      clearTimeout(pendingTimerRef.current);
      pendingTimerRef.current = null;
    }
  }, []);

  const clearSpeechWatchdog = useCallback(() => {
    if (speechWatchdogRef.current !== null) clearTimeout(speechWatchdogRef.current);
    speechWatchdogRef.current = null;
  }, []);

  const stop = useCallback(() => {
    speakTokenRef.current += 1;
    clearPendingTimer();
    clearSpeechWatchdog();
    activeUtteranceRef.current = null;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Bỏ qua nếu trình duyệt chặn thao tác speechSynthesis
      }
    }
    if (mountedRef.current) {
      setSpeaking(false);
    }
  }, [clearPendingTimer, clearSpeechWatchdog]);

  useEffect(() => {
    mountedRef.current = true;
    if (typeof window === "undefined" || !("speechSynthesis" in window)) {
      return () => {
        mountedRef.current = false;
      };
    }

    const synth = window.speechSynthesis;
    const refresh = () => {
      if (mountedRef.current) {
        setAvailable(findViVoice() !== null);
      }
    };
    refresh();

    if (typeof synth.addEventListener === "function") {
      synth.addEventListener("voiceschanged", refresh);
    }

    const handlePageHide = () => {
      stop();
    };
    window.addEventListener("pagehide", handlePageHide);

    return () => {
      mountedRef.current = false;
      if (typeof synth.removeEventListener === "function") {
        synth.removeEventListener("voiceschanged", refresh);
      }
      window.removeEventListener("pagehide", handlePageHide);
      stop();
    };
  }, [stop]);

  const speak = useCallback(
    (text: string) => {
      const normalized = text.replace(/\s+/g, " ").trim();
      if (typeof window === "undefined" || !("speechSynthesis" in window) || !normalized) {
        stop();
        return;
      }
      const voice = findViVoice();
      if (!voice) { stop(); return; }

      const synth = window.speechSynthesis;
      const token = ++speakTokenRef.current;
      // Bao gồm cả khoảng chờ trước onstart, tránh bật mic thu lại câu AI.
      if (mountedRef.current) setSpeaking(true);
      clearPendingTimer();
      clearSpeechWatchdog();
      speechWatchdogRef.current = setTimeout(() => {
        if (speakTokenRef.current === token) stop();
      }, 60000);
      activeUtteranceRef.current = null;

      const wasBusy = synth.speaking || synth.pending;
      try {
        synth.cancel();
        if (synth.paused) {
          synth.resume();
        }
      } catch {
        // Bỏ qua nếu trình duyệt không hỗ trợ resume/cancel ở trạng thái hiện tại
      }

      const startUtterance = () => {
        if (!mountedRef.current || speakTokenRef.current !== token) return;
        const utter = new SpeechSynthesisUtterance(normalized);
        utter.lang = voice.lang || "vi-VN";
        utter.voice = voice;
        utter.rate = 1;
        utter.pitch = 1;

        utter.onstart = () => {
          if (mountedRef.current && speakTokenRef.current === token) {
            setSpeaking(true);
          }
        };
        utter.onend = () => {
          if (activeUtteranceRef.current === utter) {
            activeUtteranceRef.current = null;
          }
          if (mountedRef.current && speakTokenRef.current === token) {
            clearSpeechWatchdog();
            setSpeaking(false);
          }
        };
        utter.onerror = () => {
          if (activeUtteranceRef.current === utter) {
            activeUtteranceRef.current = null;
          }
          if (mountedRef.current && speakTokenRef.current === token) {
            clearSpeechWatchdog();
            setSpeaking(false);
          }
        };

        activeUtteranceRef.current = utter;
        try {
          synth.speak(utter);
        } catch {
          activeUtteranceRef.current = null;
          if (mountedRef.current && speakTokenRef.current === token) {
            clearSpeechWatchdog();
            setSpeaking(false);
          }
        }
      };

      // Một số trình duyệt Chromium bỏ lỡ câu mới nếu gọi speak ngay cùng tick sau cancel khi đang đọc dở.
      if (wasBusy) {
        pendingTimerRef.current = setTimeout(() => {
          pendingTimerRef.current = null;
          startUtterance();
        }, 40);
      } else {
        startUtterance();
      }
    },
    [clearPendingTimer, clearSpeechWatchdog, stop],
  );

  return { available, speaking, speak, stop };
}
