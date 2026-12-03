"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  IS_MOCK_MODE,
  formatVnd,
  getAnonId,
  isAbortError,
  parseIntent,
  search,
  type IntentResponse,
  type Profile,
  type RankedOffer,
  type RelaxSuggestion,
  type SearchResponse,
  type ShoppingIntent,
} from "@/lib/api";
import {
  CATEGORY_LABELS,
  CATEGORY_SAMPLE_PROMPTS,
  COLOR_LABELS,
  formatDeadlineChip,
  getCatalogScopeMessage,
} from "@/lib/labels";
import { useVietnameseSpeech } from "@/lib/speech";
import { ConditionChips } from "./ConditionChips";
import { ErrorState } from "./ErrorState";
import { LoadingState } from "./LoadingState";
import { MarketplaceHelper } from "./MarketplaceHelper";
import { RecheckSheet } from "./RecheckSheet";
import { RejectedOffers } from "./RejectedOffers";
import { SearchResults } from "./SearchResults";
import { TempProfileCard } from "./TempProfileCard";
import { VoiceRequestBox } from "./VoiceRequestBox";
import { useAccount } from "./AccountProvider";

const MAX_INTENT_HISTORY = 10;

function pushIntentHistory(history: ShoppingIntent[], item: ShoppingIntent): ShoppingIntent[] {
  const next = [...history, item];
  return next.length > MAX_INTENT_HISTORY ? next.slice(next.length - MAX_INTENT_HISTORY) : next;
}

type WorkspaceError = {
  title?: string;
  message: string;
  hint?: string;
};

function buildWorkspaceError(err: unknown, fallback: string): WorkspaceError {
  if (err instanceof ApiError) {
    if (err.status === 429) {
      const waitSeconds =
        typeof err.retryAfterSeconds === "number" && err.retryAfterSeconds > 0
          ? Math.ceil(err.retryAfterSeconds)
          : null;
      return {
        title: "Tạm giới hạn lượt tìm kiếm",
        message: waitSeconds
          ? `Bạn gửi hơi nhanh, vui lòng chờ khoảng ${waitSeconds} giây rồi thử lại nhé.`
          : "Bạn gửi hơi nhanh, vui lòng chờ vài giây rồi thử lại nhé.",
        hint: "Giới hạn ngắn giúp hệ thống giữ ổn định. Bạn có thể đợi vài giây rồi bấm Thử lại hoặc chỉnh nhẹ chip điều kiện.",
      };
    }
    if (err.status === 503) {
      return {
        title: "Hệ thống hoặc shop đang tạm bận",
        message: err.message,
        hint: "Đợi vài giây rồi bấm Thử lại nhé — nếu một shop đang bận, SaleAI sẽ ưu tiên các shop còn phản hồi.",
      };
    }
    return {
      message: err.message,
      hint:
        err.status >= 500
          ? "Sự cố tạm thời từ máy chủ. Bạn thử lại sau vài giây nhé."
          : undefined,
    };
  }
  return {
    title: "Không kết nối được máy chủ",
    message: fallback,
    hint: "Kiểm tra lại kết nối Wi-Fi/4G trên thiết bị rồi bấm Thử lại. Nếu máy chủ đang khởi động lại, hãy chờ vài giây nhé.",
  };
}

function formatIntentPreview(target: ShoppingIntent, current: ShoppingIntent | null): string {
  const parts: string[] = [];
  const categoryDiffers = !current || target.category !== current.category;
  if (target.category && target.category !== "khac" && categoryDiffers) {
    parts.push(CATEGORY_LABELS[target.category]);
  }
  if (target.color) {
    parts.push(COLOR_LABELS[target.color]);
  }
  if (target.budget_max_vnd !== null) {
    parts.push(`≤ ${formatVnd(target.budget_max_vnd)}`);
  }
  if (parts.length === 0 && target.category && target.category !== "khac") {
    parts.push(CATEGORY_LABELS[target.category]);
  }
  if (parts.length === 0) {
    const deadline = formatDeadlineChip(target.deadline, target.deliver_by);
    if (deadline) parts.push(deadline);
  }
  return parts.slice(0, 3).join(" · ");
}

export function ShopWorkspace() {
  const account = useAccount();
  const replayHandledRef = useRef<string | null>(null);
  const [intent, setIntent] = useState<ShoppingIntent | null>(null);
  const [lastMode, setLastMode] = useState<"new" | "delta" | null>(null);
  const [changedFields, setChangedFields] = useState<string[]>([]);
  const [flashVersion, setFlashVersion] = useState(0);
  const [needsClarification, setNeedsClarification] = useState<string[]>([]);
  const [scopeNotice, setScopeNotice] = useState<string | null>(null);
  const [searchData, setSearchData] = useState<SearchResponse | null>(null);
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null);
  const [workspaceError, setWorkspaceError] = useState<WorkspaceError | null>(null);
  const [retryAction, setRetryAction] = useState<(() => void) | null>(null);
  const [selectedOffer, setSelectedOffer] = useState<RankedOffer | null>(null);
  const [tempProfile, setTempProfile] = useState<Profile | null>(null);
  // Ngăn xếp intent của phiên (chỉ trong state, tối đa 10 bước, không lưu localStorage) để "Quay lại yêu cầu trước".
  const [intentHistory, setIntentHistory] = useState<ShoppingIntent[]>([]);
  const [sessionVersion, setSessionVersion] = useState(0);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const speech = useVietnameseSpeech();
  const resultsSectionRef = useRef<HTMLDivElement | null>(null);
  const activeRequestRef = useRef<AbortController | null>(null);
  const requestIdRef = useRef(0);

  function beginRequest(): { reqId: number; signal: AbortSignal; controller: AbortController } {
    activeRequestRef.current?.abort();
    const controller = new AbortController();
    activeRequestRef.current = controller;
    const reqId = ++requestIdRef.current;
    return { reqId, signal: controller.signal, controller };
  }

  function isCurrentRequest(reqId: number, controller: AbortController): boolean {
    return (
      requestIdRef.current === reqId &&
      activeRequestRef.current === controller &&
      !controller.signal.aborted
    );
  }

  function cancelActiveRequest() {
    requestIdRef.current += 1;
    activeRequestRef.current?.abort();
    activeRequestRef.current = null;
  }

  useEffect(() => {
    if (!loadingMessage && searchData && resultsSectionRef.current) {
      const prefersReducedMotion =
        typeof window !== "undefined" &&
        typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      resultsSectionRef.current.scrollIntoView({
        behavior: prefersReducedMotion ? "auto" : "smooth",
        block: "start",
      });
    }
  }, [loadingMessage, searchData]);

  const firstSummary = searchData?.results[0]?.summary ?? "";
  const { speak: speakText, stop: stopSpeech } = speech;

  // Đọc câu tóm tắt của kết quả đầu tiên mỗi khi có kết quả mới; dừng ngay khi bắt đầu lượt mới.
  useEffect(() => {
    if (loadingMessage || !speakEnabled) {
      stopSpeech();
      return;
    }
    if (speakEnabled && firstSummary) speakText(firstSummary);
  }, [loadingMessage, searchData, speakEnabled, firstSummary, speakText, stopSpeech]);

  useEffect(() => stopSpeech, [stopSpeech]);

  useEffect(() => {
    return () => {
      requestIdRef.current += 1;
      activeRequestRef.current?.abort();
      activeRequestRef.current = null;
    };
  }, []);

  async function runSearch(targetIntent: ShoppingIntent, overrideTempProfile?: Profile | null, idempotencyKey = crypto.randomUUID()) {
    const { reqId, signal, controller } = beginRequest();
    setWorkspaceError(null);
    const activeTemp =
      targetIntent.profile_mode === "temp"
        ? (overrideTempProfile !== undefined ? overrideTempProfile : tempProfile)
        : null;
    setRetryAction(() => () => void runSearch(targetIntent, activeTemp, idempotencyKey));
    setLoadingMessage("Đang kiểm tra size, tổng tiền cả ship và hạn giao…");
    try {
      const anonId = getAnonId();
      const found = await search(targetIntent, anonId, activeTemp, signal, idempotencyKey);
      if (!isCurrentRequest(reqId, controller)) return;
      setSearchData(found);
    } catch (err) {
      if (isAbortError(err) || !isCurrentRequest(reqId, controller)) {
        return;
      }
      setWorkspaceError(
        buildWorkspaceError(err, "Chưa tải được kết quả kiểm chứng. Bạn thử lại nhé."),
      );
    } finally {
      if (isCurrentRequest(reqId, controller)) {
        activeRequestRef.current = null;
        setLoadingMessage(null);
      }
    }
  }

  async function handleSubmitText(text: string, prefetched?: IntentResponse, idempotencyKey = crypto.randomUUID()): Promise<boolean> {
    const { reqId, signal, controller } = beginRequest();
    setWorkspaceError(null);
    setScopeNotice(null);
    setRetryAction(() => () => void handleSubmitText(text, undefined, idempotencyKey));

    const canUsePrefetched = Boolean(
      prefetched && (prefetched.mode === "new" || intent !== null),
    );
    setLoadingMessage(
      canUsePrefetched
        ? "Đang kiểm tra size, tổng tiền cả ship và hạn giao…"
        : "Đang hiểu yêu cầu của bạn…",
    );

    try {
      const anonId = getAnonId();
      const parsed =
        canUsePrefetched && prefetched
          ? prefetched
          : await parseIntent(text, intent, anonId, signal);
      if (!isCurrentRequest(reqId, controller)) return false;

      if (parsed.mode === "delta" && intent) {
        setIntentHistory((h) => pushIntentHistory(h, intent));
      } else if (parsed.mode === "new") {
        setIntentHistory([]);
      }
      setIntent(parsed.intent);
      setLastMode(parsed.mode);
      setChangedFields(parsed.changed_fields);
      if (parsed.mode === "delta") {
        setFlashVersion((v) => v + 1);
      }
      // Danh mục "khac" nghĩa là ngoài phạm vi hỗ trợ hiện tại: hỏi lại thay vì tìm ra rỗng.
      const clarify =
        parsed.intent.category === "khac" && !parsed.needs_clarification.includes("category")
          ? [...parsed.needs_clarification, "category"]
          : parsed.needs_clarification;
      setNeedsClarification(clarify);

      if (clarify.length > 0) {
        setSearchData(null);
        return true;
      }

      setLoadingMessage("Đang kiểm tra size, tổng tiền cả ship và hạn giao…");
      const activeTemp = parsed.intent.profile_mode === "temp" ? tempProfile : null;
      setRetryAction(() => () => void runSearch(parsed.intent, activeTemp, idempotencyKey));
      const found = await search(parsed.intent, anonId, activeTemp, signal, idempotencyKey);
      if (!isCurrentRequest(reqId, controller)) return false;
      setSearchData(found);
      setIntent(found.intent);
      return true;
    } catch (err) {
      if (isAbortError(err) || !isCurrentRequest(reqId, controller)) {
        return false;
      }
      setWorkspaceError(
        buildWorkspaceError(err, "Chưa xử lý được yêu cầu lúc này. Bạn thử lại nhé."),
      );
      return false;
    } finally {
      if (isCurrentRequest(reqId, controller)) {
        activeRequestRef.current = null;
        setLoadingMessage(null);
      }
    }
  }

  function handleChipUpdate(nextIntent: ShoppingIntent) {
    if (intent) setIntentHistory((h) => pushIntentHistory(h, intent));
    setIntent(nextIntent);
    setLastMode(null);
    setChangedFields([]);
    setNeedsClarification([]);
    setScopeNotice(null);
    if (nextIntent.category === "khac") {
      cancelActiveRequest();
      setLoadingMessage(null);
      setWorkspaceError(null);
      setSearchData(null);
      setScopeNotice(getCatalogScopeMessage(IS_MOCK_MODE));
      return;
    }
    void runSearch(nextIntent);
  }

  function handleApplyRelax(suggestion: RelaxSuggestion) {
    if (!intent) return;
    let nextIntent: ShoppingIntent;
    if (suggestion.field === "budget_max_vnd" && typeof suggestion.new_value === "number") {
      nextIntent = {
        ...intent,
        budget_max_vnd: suggestion.new_value,
        inferred_fields: intent.inferred_fields.filter((f) => f !== "budget_max_vnd"),
      };
    } else if (suggestion.field === "deliver_by" && typeof suggestion.new_value === "string") {
      nextIntent = {
        ...intent,
        deadline: {
          kind: "date",
          weekday: null,
          inclusive: true,
          date: suggestion.new_value,
          days: null,
        },
        deliver_by: suggestion.new_value,
        inferred_fields: intent.inferred_fields.filter((f) => f !== "deadline"),
      };
    } else {
      return;
    }

    setIntentHistory((h) => pushIntentHistory(h, intent));
    setIntent(nextIntent);
    setLastMode("delta");
    setChangedFields([suggestion.field]);
    setNeedsClarification([]);
    setScopeNotice(null);
    setFlashVersion((v) => v + 1);
    void runSearch(nextIntent);
  }

  function handleUndo() {
    const previous = intentHistory[intentHistory.length - 1];
    if (!previous) return;
    setIntentHistory((h) => h.slice(0, -1));
    setIntent(previous);
    setLastMode(null);
    setChangedFields([]);
    setNeedsClarification([]);
    setScopeNotice(null);
    if (previous.category === "khac") {
      cancelActiveRequest();
      setLoadingMessage(null);
      setWorkspaceError(null);
      setSearchData(null);
      setScopeNotice(getCatalogScopeMessage(IS_MOCK_MODE));
      return;
    }
    void runSearch(previous);
  }

  function handleReset() {
    cancelActiveRequest();
    stopSpeech();
    setIntent(null);
    setLastMode(null);
    setChangedFields([]);
    setFlashVersion(0);
    setNeedsClarification([]);
    setScopeNotice(null);
    setSearchData(null);
    setLoadingMessage(null);
    setWorkspaceError(null);
    setRetryAction(null);
    setSelectedOffer(null);
    setTempProfile(null);
    setIntentHistory([]);
    setSessionVersion((v) => v + 1);
  }

  useEffect(() => {
    const replay = account.replay;
    if (!replay || replay.epoch !== account.epoch || replayHandledRef.current === replay.id) return;
    replayHandledRef.current = replay.id;
    handleReset();
    setIntent(replay.intent);
    account.clearReplay();
    void runSearch(replay.intent);
    // Một replay là một hành động người dùng, chỉ tiêu thụ một lần trong RAM.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [account.replay, account.epoch, account.clearReplay]);

  const previousIntent = intentHistory.length > 0 ? intentHistory[intentHistory.length - 1] : null;
  const previousPreview = previousIntent ? formatIntentPreview(previousIntent, intent) : "";

  return (
    <div className="space-y-4 pb-8">
      <VoiceRequestBox
        key={sessionVersion}
        hasIntent={intent !== null}
        isBusy={loadingMessage !== null}
        needsClarification={needsClarification}
        currentIntent={intent}
        getVoiceContextVersion={() => requestIdRef.current}
        speaking={speech.speaking}
        onSubmitText={handleSubmitText}
        onUserInputStart={stopSpeech}
        onVoiceSessionEnd={() => {
          cancelActiveRequest();
          if (loadingMessage) setSearchData(null);
          setLoadingMessage(null);
          stopSpeech();
        }}
      />

      {intent ? (
        <ConditionChips
          intent={intent}
          lastMode={lastMode}
          changedFields={changedFields}
          flashVersion={flashVersion}
          isBusy={loadingMessage !== null}
          onUpdateIntent={handleChipUpdate}
        />
      ) : null}

      {intent ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          {previousIntent ? (
            <button
              type="button"
              onClick={handleUndo}
              className="inline-flex min-h-[44px] min-w-0 flex-1 items-center gap-2 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-left text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50 active:bg-slate-100"
            >
              <span aria-hidden="true" className="shrink-0">
                ↩
              </span>
              <span className="min-w-0 leading-tight">
                <span className="block">Quay lại yêu cầu trước</span>
                {previousPreview ? (
                  <span className="mt-0.5 block truncate text-xs font-normal text-slate-500">
                    {previousPreview}
                  </span>
                ) : null}
              </span>
            </button>
          ) : (
            <span className="text-xs font-medium text-slate-500">
              Đang lọc theo điều kiện bên trên
            </span>
          )}

          <button
            type="button"
            onClick={handleReset}
            className="inline-flex min-h-[44px] shrink-0 items-center justify-center gap-1.5 rounded-xl border border-teal-200 bg-teal-50/70 px-3.5 py-2 text-sm font-semibold text-teal-800 shadow-sm transition hover:bg-teal-100 active:bg-teal-200/70"
          >
            <span aria-hidden="true">↺</span>
            <span>Tìm mới</span>
          </button>
        </div>
      ) : null}

      {scopeNotice ? (
        <div
          role="status"
          aria-live="polite"
          className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3.5 text-sm font-medium text-amber-950 shadow-sm"
        >
          <p>{scopeNotice}</p>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {CATEGORY_SAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                disabled={loadingMessage !== null}
                onClick={() => void handleSubmitText(prompt)}
                className="min-h-[44px] rounded-full border border-amber-300 bg-white px-3.5 py-2 text-left text-xs font-medium text-teal-800 transition hover:bg-teal-50 disabled:opacity-50"
              >
                “{prompt}”
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {intent?.profile_mode === "temp" ? (
        <TempProfileCard
          value={tempProfile}
          isBusy={loadingMessage !== null}
          onApply={(nextTemp) => {
            setTempProfile(nextTemp);
            if (intent.category === "khac") {
              setScopeNotice(getCatalogScopeMessage(IS_MOCK_MODE));
              return;
            }
            void runSearch(intent, nextTemp);
          }}
        />
      ) : null}

      {loadingMessage ? (
        <LoadingState
          title={loadingMessage}
          hint="SaleAI chỉ giữ lại những mẫu đạt điều kiện đã kiểm chứng."
        />
      ) : null}

      {workspaceError ? (
        <ErrorState
          title={workspaceError.title}
          message={workspaceError.message}
          hint={workspaceError.hint}
          onRetry={retryAction ?? undefined}
        />
      ) : null}

      {!loadingMessage && searchData ? (
        <div ref={resultsSectionRef} className="scroll-mt-16 space-y-4">
          {searchData.unavailable_shops.length > 0 ? (
            <p role="status" className="rounded-xl bg-amber-50 p-3 text-sm text-amber-950">
              Chưa tải được {searchData.unavailable_shops.join(", ")}. Đây là kết quả từ các shop còn phản hồi.
            </p>
          ) : null}
          <SearchResults
            results={searchData.results}
            relaxSuggestions={searchData.relax_suggestions}
            isBusy={loadingMessage !== null}
            speech={
              speech.available
                ? { enabled: speakEnabled, onToggle: () => setSpeakEnabled((v) => !v) }
                : undefined
            }
            rejectedCount={searchData.rejected.length}
            onSelectOffer={(ranked) => setSelectedOffer(ranked)}
            onApplyRelax={handleApplyRelax}
          />
          <RejectedOffers
            key={searchData.checked_at}
            rejected={searchData.rejected}
          />
        </div>
      ) : null}

      {intent ? <MarketplaceHelper intent={intent} /> : null}

      {/* Thẻ dẫn đường gọn sang tính năng phối trọn bộ /outfit */}
      <aside
        aria-label="Khám phá tính năng phối trọn bộ"
        className="rounded-2xl border border-pink-200/80 bg-gradient-to-r from-pink-50/90 via-white to-teal-50/80 p-4 shadow-sm"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 flex-1">
            <span className="inline-flex items-center rounded-full bg-pink-100/90 px-2.5 py-0.5 text-[11px] font-bold text-pink-800">
              Gợi ý combo
            </span>
            <h2 className="mt-1.5 text-sm font-extrabold leading-snug text-slate-900">
              Phối trọn bộ áo + quần theo ngân sách
            </h2>
            <p className="mt-0.5 text-xs leading-relaxed text-slate-600">
              Chọn loại áo, quần, size và ngân sách trọn bộ — SaleAI ghép sẵn bộ và kiểm tổng tiền gồm ship.
            </p>
          </div>
          <Link
            href="/outfit"
            className="inline-flex min-h-[44px] w-full shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-teal-700 px-4 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 motion-reduce:transition-none sm:w-auto"
          >
            <span>Mở phối bộ</span>
            <span aria-hidden="true">→</span>
          </Link>
        </div>
      </aside>

      {selectedOffer && intent ? (
        <RecheckSheet
          ranked={selectedOffer}
          intent={intent}
          tempProfile={tempProfile}
          onClose={() => setSelectedOffer(null)}
        />
      ) : null}
    </div>
  );
}
