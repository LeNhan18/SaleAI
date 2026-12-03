"use client";

type SpeechRecognitionAlternativeLike = {
  readonly transcript: string;
  readonly confidence: number;
};

type SpeechRecognitionResultLike = {
  readonly isFinal: boolean;
  readonly length: number;
  item(index: number): SpeechRecognitionAlternativeLike;
  readonly [index: number]: SpeechRecognitionAlternativeLike;
};

type SpeechRecognitionResultListLike = {
  readonly length: number;
  item(index: number): SpeechRecognitionResultLike;
  readonly [index: number]: SpeechRecognitionResultLike;
};

type SpeechRecognitionEventLike = Event & {
  readonly resultIndex: number;
  readonly results: SpeechRecognitionResultListLike;
};

type SpeechRecognitionErrorEventLike = Event & {
  readonly error: string;
  readonly message?: string;
};

type SpeechRecognitionInstance = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  onstart: (() => void) | null;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

type SpeechRecognitionConstructor = new () => SpeechRecognitionInstance;

type WindowWithSpeechRecognition = Window & {
  SpeechRecognition?: SpeechRecognitionConstructor;
  webkitSpeechRecognition?: SpeechRecognitionConstructor;
};

export const WEB_SPEECH_PRIVACY_NOTE =
  "Trình duyệt có thể gửi âm thanh tới dịch vụ nhận dạng giọng nói của nhà cung cấp trình duyệt.";

export type WebSpeechSessionCallbacks = {
  onStart?: () => void;
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (message: string, code: string) => void;
  onEnd: () => void;
};

export type WebSpeechSession = {
  stop: () => void;
  abort: () => void;
};

function getSpeechRecognitionConstructor(): SpeechRecognitionConstructor | null {
  if (typeof window === "undefined") return null;
  const win = window as WindowWithSpeechRecognition;
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

export function isWebSpeechSupported(): boolean {
  return getSpeechRecognitionConstructor() !== null;
}

export function mapWebSpeechError(code: string): string {
  switch (code) {
    case "not-allowed":
    case "service-not-allowed":
      return "Trình duyệt chưa có quyền dùng micro. Bạn cấp quyền hoặc gõ yêu cầu ở ô bên dưới nhé.";
    case "audio-capture":
      return "Không tìm thấy micro trên thiết bị. Bạn gõ yêu cầu ở ô bên dưới nhé.";
    case "no-speech":
      return "Chưa nghe rõ câu nói. Bạn thử nói lại gần micro hơn hoặc gõ yêu cầu nhé.";
    case "network":
      return "Không kết nối được dịch vụ nhận diện giọng nói của trình duyệt. Bạn gõ yêu cầu ở ô bên dưới nhé.";
    case "language-not-supported":
      return "Trình duyệt chưa hỗ trợ nhận diện tiếng Việt. Bạn gõ yêu cầu ở ô bên dưới nhé.";
    default:
      return "Chưa nhận diện được giọng nói trên trình duyệt. Bạn thử lại hoặc gõ yêu cầu nhé.";
  }
}

export function startWebSpeechSession(
  callbacks: WebSpeechSessionCallbacks,
  lang = "vi-VN",
): WebSpeechSession | null {
  const Ctor = getSpeechRecognitionConstructor();
  if (!Ctor) {
    callbacks.onError(
      "Trình duyệt chưa hỗ trợ nhận diện giọng nói trực tiếp. Bạn gõ yêu cầu ở ô bên dưới nhé.",
      "unsupported",
    );
    return null;
  }

  let recognition: SpeechRecognitionInstance;
  try {
    recognition = new Ctor();
  } catch {
    callbacks.onError(
      "Không khởi tạo được nhận diện giọng nói trên trình duyệt. Bạn gõ yêu cầu ở ô bên dưới nhé.",
      "init-failed",
    );
    return null;
  }

  recognition.lang = lang;
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  let finalBuffer = "";
  let latestInterim = "";
  let emittedFinal = false;
  let aborted = false;
  let ended = false;

  const cleanupHandlers = () => {
    recognition.onstart = null;
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.onend = null;
  };

  recognition.onstart = () => {
    if (aborted) return;
    callbacks.onStart?.();
  };

  recognition.onresult = (event) => {
    if (aborted) return;
    let finalPart = "";
    let interimPart = "";
    const total = event.results.length;
    for (let i = 0; i < total; i += 1) {
      const result = event.results.item(i);
      const alternative = result.item(0);
      const piece = alternative?.transcript?.trim();
      if (!piece) continue;
      if (result.isFinal) {
        finalPart += `${piece} `;
      } else {
        interimPart += `${piece} `;
      }
    }
    finalBuffer = finalPart.trim();
    latestInterim = interimPart.trim();

    const preview = [finalBuffer, latestInterim].filter(Boolean).join(" ").trim();
    if (preview) {
      callbacks.onInterim(preview);
    }
  };

  recognition.onerror = (event) => {
    if (aborted || event.error === "aborted") {
      return;
    }
    // Nếu đã có nội dung nói được nhưng trình duyệt báo no-speech lúc im lặng, ưu tiên trả transcript ở onend.
    if (event.error === "no-speech" && (finalBuffer || latestInterim)) {
      return;
    }
    callbacks.onError(mapWebSpeechError(event.error), event.error);
  };

  recognition.onend = () => {
    if (ended) return;
    ended = true;
    cleanupHandlers();

    if (!aborted && !emittedFinal) {
      const combined = [finalBuffer, latestInterim].filter(Boolean).join(" ").trim();
      if (combined) {
        emittedFinal = true;
        callbacks.onFinal(combined);
      }
    }
    callbacks.onEnd();
  };

  try {
    recognition.start();
  } catch {
    cleanupHandlers();
    callbacks.onError(
      "Không bắt đầu được nhận diện giọng nói trên trình duyệt. Bạn thử lại hoặc gõ yêu cầu nhé.",
      "start-failed",
    );
    return null;
  }

  return {
    stop() {
      if (ended || aborted) return;
      try {
        recognition.stop();
      } catch {
        // Bỏ qua nếu phiên đã dừng
      }
    },
    abort() {
      if (aborted) return;
      aborted = true;
      ended = true;
      cleanupHandlers();
      try {
        recognition.abort();
      } catch {
        // Bỏ qua nếu phiên đã dừng
      }
    },
  };
}
