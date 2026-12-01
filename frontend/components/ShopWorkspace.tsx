"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  getAnonId,
  parseIntent,
  search,
  type Profile,
  type RankedOffer,
  type RelaxSuggestion,
  type SearchResponse,
  type ShoppingIntent,
} from "@/lib/api";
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

export function ShopWorkspace() {
  const [intent, setIntent] = useState<ShoppingIntent | null>(null);
  const [lastMode, setLastMode] = useState<"new" | "delta" | null>(null);
  const [changedFields, setChangedFields] = useState<string[]>([]);
  const [flashVersion, setFlashVersion] = useState(0);
  const [needsClarification, setNeedsClarification] = useState<string[]>([]);
  const [searchData, setSearchData] = useState<SearchResponse | null>(null);
  const [loadingMessage, setLoadingMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [retryAction, setRetryAction] = useState<(() => void) | null>(null);
  const [selectedOffer, setSelectedOffer] = useState<RankedOffer | null>(null);
  const [tempProfile, setTempProfile] = useState<Profile | null>(null);
  // Ngăn xếp intent của phiên (chỉ trong state, không lưu localStorage) để "Quay lại yêu cầu trước".
  const [intentHistory, setIntentHistory] = useState<ShoppingIntent[]>([]);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const speech = useVietnameseSpeech();
  const resultsSectionRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!loadingMessage && searchData && resultsSectionRef.current) {
      resultsSectionRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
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

  async function runSearch(targetIntent: ShoppingIntent, overrideTempProfile?: Profile | null) {
    setErrorMessage(null);
    const activeTemp =
      targetIntent.profile_mode === "temp"
        ? (overrideTempProfile !== undefined ? overrideTempProfile : tempProfile)
        : null;
    setRetryAction(() => () => void runSearch(targetIntent, activeTemp));
    setLoadingMessage("Đang kiểm tra size, tổng tiền cả ship và hạn giao…");
    try {
      const anonId = getAnonId();
      const found = await search(targetIntent, anonId, activeTemp);
      setSearchData(found);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Chưa tải được kết quả kiểm chứng. Bạn thử lại nhé.";
      setErrorMessage(msg);
    } finally {
      setLoadingMessage(null);
    }
  }

  async function handleSubmitText(text: string) {
    setErrorMessage(null);
    setRetryAction(() => () => void handleSubmitText(text));
    setLoadingMessage("Đang hiểu yêu cầu của bạn…");
    try {
      const anonId = getAnonId();
      const parsed = await parseIntent(text, intent, anonId);
      if (parsed.mode === "delta" && intent) {
        setIntentHistory((h) => [...h, intent]);
      } else if (parsed.mode === "new") {
        setIntentHistory([]);
      }
      setIntent(parsed.intent);
      setLastMode(parsed.mode);
      setChangedFields(parsed.changed_fields);
      if (parsed.mode === "delta") {
        setFlashVersion((v) => v + 1);
      }
      // Danh mục "khac" nghĩa là ngoài catalog demo: hỏi lại bằng câu rõ ràng thay vì tìm ra rỗng.
      const clarify =
        parsed.intent.category === "khac" && !parsed.needs_clarification.includes("category")
          ? [...parsed.needs_clarification, "category"]
          : parsed.needs_clarification;
      setNeedsClarification(clarify);

      if (clarify.length > 0) {
        setSearchData(null);
        return;
      }

      setLoadingMessage("Đang kiểm tra size, tổng tiền cả ship và hạn giao…");
      const activeTemp = parsed.intent.profile_mode === "temp" ? tempProfile : null;
      const found = await search(parsed.intent, anonId, activeTemp);
      setSearchData(found);
      setIntent(found.intent);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Chưa xử lý được yêu cầu lúc này. Bạn thử lại nhé.";
      setErrorMessage(msg);
    } finally {
      setLoadingMessage(null);
    }
  }

  function handleChipUpdate(nextIntent: ShoppingIntent) {
    if (intent) setIntentHistory((h) => [...h, intent]);
    setIntent(nextIntent);
    setLastMode(null);
    setChangedFields([]);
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

    setIntentHistory((h) => [...h, intent]);
    setIntent(nextIntent);
    setLastMode("delta");
    setChangedFields([suggestion.field]);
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
    void runSearch(previous);
  }

  return (
    <div className="space-y-4 pb-8">
      <VoiceRequestBox
        hasIntent={intent !== null}
        isBusy={loadingMessage !== null}
        needsClarification={needsClarification}
        onSubmitText={(text) => void handleSubmitText(text)}
        onUserInputStart={stopSpeech}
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

      {intentHistory.length > 0 ? (
        <button
          type="button"
          onClick={handleUndo}
          disabled={loadingMessage !== null}
          className="inline-flex min-h-[44px] items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 shadow-sm transition hover:bg-slate-50 disabled:opacity-50"
        >
          <span aria-hidden="true">↩</span>
          <span>Quay lại yêu cầu trước</span>
        </button>
      ) : null}

      {intent?.profile_mode === "temp" ? (
        <TempProfileCard
          value={tempProfile}
          isBusy={loadingMessage !== null}
          onApply={(nextTemp) => {
            setTempProfile(nextTemp);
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

      {errorMessage ? (
        <ErrorState message={errorMessage} onRetry={retryAction ?? undefined} />
      ) : null}

      {!loadingMessage && searchData ? (
        <div ref={resultsSectionRef} className="scroll-mt-16 space-y-4">
          {searchData.unavailable_shops.length ? (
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
