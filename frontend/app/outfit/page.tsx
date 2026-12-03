"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  formatVnd,
  isAbortError,
  planOutfit,
  type OutfitBottomCategory,
  type OutfitItem,
  type OutfitPlan,
  type OutfitRequest,
  type OutfitTopCategory,
} from "@/lib/api";
import { ErrorState } from "@/components/ErrorState";
import { LoadingState } from "@/components/LoadingState";
import { SaleMascot } from "@/components/SaleMascot";

const TOP_OPTIONS: { value: OutfitTopCategory; label: string }[] = [
  { value: "ao_so_mi", label: "Áo sơ mi" },
  { value: "ao_thun", label: "Áo thun" },
];

const BOTTOM_OPTIONS: { value: OutfitBottomCategory; label: string }[] = [
  { value: "quan_tay", label: "Quần tây" },
  { value: "quan_jean", label: "Quần jean" },
];

const SIZE_OPTIONS = ["M", "L", "XL"] as const;

const QUICK_BUDGETS: { value: number; label: string }[] = [
  { value: 700000, label: "700.000đ" },
  { value: 900000, label: "900.000đ" },
  { value: 1200000, label: "1.200.000đ" },
];

type OutfitSlotKind = OutfitTopCategory | OutfitBottomCategory;

function GarmentIcon({ kind }: { kind: OutfitSlotKind }) {
  if (kind === "quan_tay" || kind === "quan_jean") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 64 64"
        fill="none"
        className="h-11 w-11 shrink-0"
      >
        <path
          d="M20 10H44L47 56H35L32 29L29 56H17L20 10Z"
          fill={kind === "quan_jean" ? "#DBEAFE" : "#F1F5F9"}
          stroke={kind === "quan_jean" ? "#3B82F6" : "#64748B"}
          strokeWidth="2.2"
          strokeLinejoin="round"
        />
        <path
          d="M20 16H44"
          stroke={kind === "quan_jean" ? "#2563EB" : "#475569"}
          strokeWidth="1.8"
        />
        <path
          d="M32 10V27"
          stroke={kind === "quan_jean" ? "#60A5FA" : "#94A3B8"}
          strokeWidth="1.6"
          strokeDasharray="2.5 2.5"
        />
      </svg>
    );
  }

  if (kind === "ao_thun") {
    return (
      <svg
        aria-hidden="true"
        viewBox="0 0 64 64"
        fill="none"
        className="h-11 w-11 shrink-0"
      >
        <path
          d="M21 13L11 21L16 31L21 28V54H43V28L48 31L53 21L43 13L38 16C35 19 29 19 26 16L21 13Z"
          fill="#FFF0F7"
          stroke="#D82D8B"
          strokeWidth="2.2"
          strokeLinejoin="round"
        />
        <path
          d="M25 15C28 20 36 20 39 15"
          stroke="#A50064"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
    );
  }

  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 64 64"
      fill="none"
      className="h-11 w-11 shrink-0"
    >
      <path
        d="M23 12L10 20L7 43L15 45L19 29V55H45V29L49 45L57 43L54 20L41 12L32 18L23 12Z"
        fill="#FFFFFF"
        stroke="#D82D8B"
        strokeWidth="2.2"
        strokeLinejoin="round"
      />
      <path
        d="M23 12L28 21L32 17L36 21L41 12"
        fill="#FFE0EF"
        stroke="#D82D8B"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path d="M32 18V55" stroke="#F45CA5" strokeWidth="1.5" />
      <circle cx="32" cy="27" r="1.3" fill="#A50064" />
      <circle cx="32" cy="36" r="1.3" fill="#A50064" />
      <circle cx="32" cy="45" r="1.3" fill="#A50064" />
    </svg>
  );
}

function OutfitItemCard({
  item,
  slotLabel,
  slotKind,
}: {
  item: OutfitItem;
  slotLabel: string;
  slotKind: OutfitSlotKind;
}) {
  return (
    <article
      className={`card-pop rounded-2xl border bg-white p-4 shadow-sm ${
        item.trust_warning ? "border-amber-300" : "border-slate-200/90"
      }`}
    >
      <div className="flex items-start gap-3">
        <div className="flex h-16 w-16 shrink-0 flex-col items-center justify-center rounded-xl border border-teal-100 bg-teal-50/40 p-1">
          <GarmentIcon kind={slotKind} />
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-bold text-teal-800">
              {slotLabel}
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
              Size {item.size}
            </span>
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
              Màu: {item.color_label}
            </span>
          </div>

          <h3 className="mt-1.5 text-base font-bold leading-snug text-slate-900">
            {item.title}
          </h3>
          <p className="mt-0.5 text-sm text-slate-600">{item.shop_name}</p>
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-baseline justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2.5">
        <div className="space-y-0.5 text-xs text-slate-600">
          <p>
            Giá {formatVnd(item.price_vnd)} + ship {formatVnd(item.shipping_fee_vnd)}
          </p>
          {item.verified_discount_vnd > 0 ? (
            <p className="font-semibold text-emerald-700">
              Đã trừ giảm giá xác minh {formatVnd(item.verified_discount_vnd)}
            </p>
          ) : null}
        </div>
        <div className="text-right">
          <span className="block text-[11px] font-medium text-slate-500">Tổng món này</span>
          <span className="text-base font-extrabold text-teal-700">
            {formatVnd(item.subtotal_vnd)}
          </span>
        </div>
      </div>

      {item.trust_warning ? (
        <div
          role="note"
          aria-label="Cảnh báo cần cẩn trọng"
          className="mt-3 rounded-xl border-2 border-amber-400 bg-amber-50 px-3.5 py-2.5 text-amber-950"
        >
          <div className="flex items-center gap-1.5 text-xs font-extrabold text-amber-950">
            <span
              aria-hidden="true"
              className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-400 text-xs font-black text-amber-950"
            >
              !
            </span>
            <span>Cần cẩn trọng</span>
          </div>
          <p className="mt-1 text-sm font-semibold leading-snug text-amber-950">
            {item.trust_warning}
          </p>
        </div>
      ) : null}
    </article>
  );
}

function parseBudgetInput(raw: string): number | null {
  const digits = raw.replace(/\D/g, "");
  if (!digits) return null;
  const parsed = Number.parseInt(digits, 10);
  if (!Number.isFinite(parsed) || parsed < 0 || parsed > 999_999_999) {
    return null;
  }
  return parsed;
}

type OutfitErrorState = {
  isNotFound: boolean;
  message: string;
};

export default function OutfitPage() {
  const router = useRouter();
  const [topCategory, setTopCategory] = useState<OutfitTopCategory>("ao_so_mi");
  const [topSize, setTopSize] = useState<string>("L");
  const [bottomCategory, setBottomCategory] = useState<OutfitBottomCategory>("quan_tay");
  const [bottomSize, setBottomSize] = useState<string>("L");
  const [budgetInput, setBudgetInput] = useState<string>("900000");

  const [loading, setLoading] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [apiError, setApiError] = useState<OutfitErrorState | null>(null);
  const [plan, setPlan] = useState<OutfitPlan | null>(null);
  const [lastRequest, setLastRequest] = useState<OutfitRequest | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  async function runPlan(payload: OutfitRequest) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setLoading(true);
    setValidationError(null);
    setApiError(null);

    try {
      const result = await planOutfit(payload, controller.signal);
      if (abortRef.current !== controller) return;
      setPlan(result);
      setLastRequest(payload);
    } catch (err: unknown) {
      if (isAbortError(err) || abortRef.current !== controller) return;
      setPlan(null);
      if (err instanceof ApiError && err.status === 404) {
        setApiError({
          isNotFound: true,
          message: "Tính năng phối bộ chỉ bật ở chế độ cửa hàng mô phỏng.",
        });
      } else if (err instanceof ApiError) {
        setApiError({
          isNotFound: false,
          message: err.message || "Chưa ghép được bộ đồ lúc này, bạn thử lại nhé.",
        });
      } else {
        setApiError({
          isNotFound: false,
          message: "Chưa ghép được bộ đồ lúc này, bạn thử lại nhé.",
        });
      }
    } finally {
      if (abortRef.current === controller) {
        setLoading(false);
      }
    }
  }

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const budget = parseBudgetInput(budgetInput);
    if (budget === null) {
      setValidationError("Bạn nhập ngân sách hợp lệ (từ 0đ đến 999.999.999đ) giúp mình nhé.");
      return;
    }
    void runPlan({
      top_category: topCategory,
      top_size: topSize,
      bottom_category: bottomCategory,
      bottom_size: bottomSize,
      budget_max_vnd: budget,
    });
  }

  const parsedBudget = parseBudgetInput(budgetInput);

  return (
    <div className="space-y-4 pb-8">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h1 className="text-xl font-extrabold text-slate-900">Phối đồ trọn bộ</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Chọn áo, quần và ngân sách tối đa — SaleAI ghép bộ còn hàng và tính đủ phí giao.
          </p>
        </div>
        <Link
          href="/"
          className="inline-flex min-h-[44px] shrink-0 items-center rounded-xl border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          Về tìm đồ
        </Link>
      </div>

      <form
        onSubmit={handleSubmit}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
      >
        {/* Phần Áo */}
        <fieldset className="space-y-2.5">
          <legend className="text-xs font-bold uppercase tracking-wide text-slate-500">
            1. Chọn áo
          </legend>
          <div className="grid grid-cols-2 gap-2">
            {TOP_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={topCategory === opt.value}
                onClick={() => setTopCategory(opt.value)}
                className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                  topCategory === opt.value
                    ? "border-teal-700 bg-teal-700 text-white shadow-sm"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-teal-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div>
            <span className="text-xs font-semibold text-slate-600">Size áo</span>
            <div className="mt-1 grid grid-cols-3 gap-2">
              {SIZE_OPTIONS.map((sz) => (
                <button
                  key={sz}
                  type="button"
                  aria-pressed={topSize === sz}
                  onClick={() => setTopSize(sz)}
                  className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                    topSize === sz
                      ? "border-teal-600 bg-teal-50 text-teal-900 ring-1 ring-inset ring-teal-300"
                      : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-teal-50/60"
                  }`}
                >
                  Size {sz}
                </button>
              ))}
            </div>
          </div>
        </fieldset>

        {/* Phần Quần */}
        <fieldset className="space-y-2.5 border-t border-slate-100 pt-4">
          <legend className="text-xs font-bold uppercase tracking-wide text-slate-500">
            2. Chọn quần
          </legend>
          <div className="grid grid-cols-2 gap-2">
            {BOTTOM_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                aria-pressed={bottomCategory === opt.value}
                onClick={() => setBottomCategory(opt.value)}
                className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                  bottomCategory === opt.value
                    ? "border-teal-700 bg-teal-700 text-white shadow-sm"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-teal-50"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div>
            <span className="text-xs font-semibold text-slate-600">Size quần</span>
            <div className="mt-1 grid grid-cols-3 gap-2">
              {SIZE_OPTIONS.map((sz) => (
                <button
                  key={sz}
                  type="button"
                  aria-pressed={bottomSize === sz}
                  onClick={() => setBottomSize(sz)}
                  className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-bold transition ${
                    bottomSize === sz
                      ? "border-teal-600 bg-teal-50 text-teal-900 ring-1 ring-inset ring-teal-300"
                      : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-teal-50/60"
                  }`}
                >
                  Size {sz}
                </button>
              ))}
            </div>
          </div>
        </fieldset>

        {/* Ngân sách trọn bộ */}
        <div className="space-y-2.5 border-t border-slate-100 pt-4">
          <label className="block">
            <span className="text-xs font-bold uppercase tracking-wide text-slate-500">
              3. Ngân sách trọn bộ (VND)
            </span>
            <input
              type="number"
              inputMode="numeric"
              min={0}
              max={999999999}
              step={50000}
              value={budgetInput}
              onChange={(e) => {
                setBudgetInput(e.target.value);
                if (validationError) setValidationError(null);
              }}
              placeholder="900000"
              className="mt-1.5 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base font-semibold text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
            />
          </label>

          <div className="grid grid-cols-3 gap-2" role="group" aria-label="Chọn nhanh ngân sách">
            {QUICK_BUDGETS.map((preset) => {
              const active = parsedBudget === preset.value;
              return (
                <button
                  key={preset.value}
                  type="button"
                  aria-pressed={active}
                  onClick={() => {
                    setBudgetInput(String(preset.value));
                    if (validationError) setValidationError(null);
                  }}
                  className={`min-h-[44px] rounded-xl border px-2 py-2 text-xs font-bold transition ${
                    active
                      ? "border-teal-600 bg-teal-50 text-teal-900 ring-1 ring-inset ring-teal-300"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-teal-50/60"
                  }`}
                >
                  {preset.label}
                </button>
              );
            })}
          </div>

          {validationError ? (
            <p role="alert" className="text-xs font-semibold text-rose-700">
              {validationError}
            </p>
          ) : null}
        </div>

        <button
          type="submit"
          disabled={loading}
          className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:opacity-60"
        >
          {loading ? "Đang ghép bộ…" : "Ghép bộ trong ngân sách"}
        </button>
      </form>

      {/* Trạng thái đang tải */}
      {loading ? (
        <LoadingState
          title="Đang ghép bộ theo ngân sách…"
          hint="Kiểm tra giá niêm yết, phí giao từng món và tồn kho đúng size."
        />
      ) : null}

      {/* Trạng thái lỗi (bao gồm 404 khi tắt DEMO_MODE) */}
      {!loading && apiError ? (
        <ErrorState
          title={apiError.isNotFound ? "Tính năng chưa được bật" : "Chưa ghép được bộ đồ"}
          message={apiError.message}
          onRetry={
            !apiError.isNotFound && lastRequest
              ? () => void runPlan(lastRequest)
              : undefined
          }
          retryLabel="Thử lại"
          onBack={() => router.push("/")}
          backLabel="Quay về tìm đồ"
        />
      ) : null}

      {/* Kết quả ghép bộ */}
      {!loading && !apiError && plan ? (
        <section aria-live="polite" className="space-y-3">
          {/* Thẻ trạng thái ngân sách */}
          {plan.budget_status === "pass" ? (
            <div className="card-pop rounded-2xl border border-emerald-200 bg-emerald-50/90 p-4 shadow-sm">
              <div className="flex items-start gap-3">
                <SaleMascot mood="celebrate" size="sm" />
                <div className="min-w-0 flex-1">
                  <span className="inline-flex items-center rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-extrabold text-emerald-900">
                    ✓ Trong ngân sách
                  </span>
                  {plan.total_vnd !== null ? (
                    <p className="mt-1.5 text-lg font-extrabold text-slate-900">
                      Tổng bộ đồ: <span className="text-emerald-800">{formatVnd(plan.total_vnd)}</span>
                    </p>
                  ) : null}
                  {plan.remaining_vnd !== null ? (
                    <p className="mt-0.5 text-sm font-semibold text-emerald-900">
                      Còn dư {formatVnd(plan.remaining_vnd)} trong ngân sách{" "}
                      {formatVnd(plan.budget_max_vnd)}.
                    </p>
                  ) : null}
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">{plan.message}</p>
                </div>
              </div>
            </div>
          ) : plan.budget_status === "fail" ? (
            <div className="card-pop rounded-2xl border border-rose-200 bg-rose-50/90 p-4 shadow-sm">
              <div className="flex items-start gap-3">
                <SaleMascot mood="oops" size="sm" />
                <div className="min-w-0 flex-1">
                  <span className="inline-flex items-center rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-extrabold text-rose-900">
                    Vượt ngân sách
                  </span>
                  {plan.total_vnd !== null ? (
                    <p className="mt-1.5 text-lg font-extrabold text-slate-900">
                      Tổng thấp nhất:{" "}
                      <span className="text-rose-800">{formatVnd(plan.total_vnd)}</span>
                    </p>
                  ) : null}
                  {plan.over_budget_vnd !== null ? (
                    <p className="mt-0.5 text-sm font-semibold text-rose-900">
                      Vượt {formatVnd(plan.over_budget_vnd)} so với ngân sách{" "}
                      {formatVnd(plan.budget_max_vnd)}.
                    </p>
                  ) : null}
                  <p className="mt-1 text-xs leading-relaxed text-slate-700">{plan.message}</p>
                </div>
              </div>
            </div>
          ) : (
            <div className="card-pop rounded-2xl border border-amber-300 bg-amber-50/90 p-4 shadow-sm">
              <div className="flex items-start gap-3">
                <SaleMascot mood="thinking" size="sm" />
                <div className="min-w-0 flex-1">
                  <span className="inline-flex items-center rounded-full bg-amber-200/80 px-2.5 py-0.5 text-xs font-extrabold text-amber-950">
                    ? Chưa xác minh đủ bộ
                  </span>
                  <p className="mt-1.5 text-sm font-semibold leading-relaxed text-amber-950">
                    {plan.message}
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Danh sách 2 món */}
          {plan.items.length > 0 ? (
            <div className="space-y-3">
              {plan.items.map((item, idx) => (
                <OutfitItemCard
                  key={`${item.offer_id}-${idx}`}
                  item={item}
                  slotLabel={idx === 0 ? "Áo" : "Quần"}
                  slotKind={
                    idx === 0
                      ? (lastRequest?.top_category ?? topCategory)
                      : (lastRequest?.bottom_category ?? bottomCategory)
                  }
                />
              ))}
            </div>
          ) : null}

          {/* Ghi chú tách đơn & phí ship riêng */}
          <div className="rounded-2xl border border-teal-200/80 bg-teal-50/50 px-3.5 py-3 text-xs leading-relaxed text-slate-700">
            <strong className="font-bold text-teal-900">Lưu ý về đơn và phí giao:</strong> Mỗi món
            là một đơn hàng riêng với phí giao riêng. Tổng bộ đồ đã cộng đủ phí ship và giảm giá đã
            xác minh; voucher MoMo (nếu có) được kiểm tra khi mở từng món.
          </div>
        </section>
      ) : null}
    </div>
  );
}
