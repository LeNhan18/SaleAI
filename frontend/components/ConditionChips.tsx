"use client";

import { useState } from "react";
import {
  formatVnd,
  type Category,
  type Color,
  type Fit,
  type IntentField,
  type ShoppingIntent,
} from "@/lib/api";
import {
  CATEGORY_LABELS,
  COLOR_LABELS,
  FIT_LABELS,
  formatDeadlineChip,
} from "@/lib/labels";

export type ConditionChipsProps = {
  intent: ShoppingIntent;
  lastMode: "new" | "delta" | null;
  changedFields: string[];
  flashVersion: number;
  isBusy: boolean;
  onUpdateIntent: (next: ShoppingIntent) => void;
};

type EditableField = "category" | "color" | "budget_max_vnd" | "deadline" | "fit" | "profile_mode";

const CATEGORY_OPTIONS: Category[] = [
  "ao_so_mi",
  "ao_thun",
  "quan_tay",
  "quan_jean",
  "vay",
  "tui_xach",
  "khac",
];

const COLOR_OPTIONS: Color[] = [
  "trang",
  "xanh_nhat",
  "xanh_navy",
  "den",
  "xam",
  "be",
  "hong",
  "khac",
];

const BUDGET_PRESETS = [300000, 400000, 500000, 600000, 800000, 1000000];
const FIT_OPTIONS: Fit[] = ["om", "regular", "rong"];

function removeInferred(inferred: IntentField[], field: IntentField): IntentField[] {
  return inferred.filter((f) => f !== field);
}

export function ConditionChips({
  intent,
  lastMode,
  changedFields,
  flashVersion,
  isBusy,
  onUpdateIntent,
}: ConditionChipsProps) {
  const [editing, setEditing] = useState<EditableField | null>(null);
  const [budgetDraft, setBudgetDraft] = useState<string>("");
  const [dateDraft, setDateDraft] = useState<string>("");

  function openEditor(field: EditableField) {
    if (isBusy) return;
    if (editing === field) {
      setEditing(null);
      return;
    }
    if (field === "budget_max_vnd") {
      setBudgetDraft(intent.budget_max_vnd ? String(intent.budget_max_vnd) : "");
    }
    if (field === "deadline") {
      setDateDraft(intent.deliver_by ?? "");
    }
    setEditing(field);
  }

  function isInferred(field: IntentField): boolean {
    return intent.inferred_fields.includes(field);
  }

  function shouldFlash(field: string): boolean {
    return lastMode === "delta" && changedFields.includes(field);
  }

  function applyUpdate(patch: Partial<ShoppingIntent>, clearInferred?: IntentField) {
    const nextInferred = clearInferred
      ? removeInferred(intent.inferred_fields, clearInferred)
      : intent.inferred_fields;
    setEditing(null);
    onUpdateIntent({
      ...intent,
      ...patch,
      inferred_fields: nextInferred,
    });
  }

  const deadlineLabel = formatDeadlineChip(intent.deadline, intent.deliver_by);

  type ChipItem = {
    field: EditableField;
    label: string;
    inferred: boolean;
    flash: boolean;
  };

  const chips: ChipItem[] = [];

  if (intent.category) {
    chips.push({
      field: "category",
      label: CATEGORY_LABELS[intent.category],
      inferred: isInferred("category"),
      flash: shouldFlash("category"),
    });
  }

  if (intent.color) {
    chips.push({
      field: "color",
      label: COLOR_LABELS[intent.color],
      inferred: isInferred("color"),
      flash: shouldFlash("color"),
    });
  }

  if (intent.budget_max_vnd !== null) {
    chips.push({
      field: "budget_max_vnd",
      label: `≤ ${formatVnd(intent.budget_max_vnd)} cả ship`,
      inferred: isInferred("budget_max_vnd"),
      flash: shouldFlash("budget_max_vnd"),
    });
  }

  if (deadlineLabel) {
    chips.push({
      field: "deadline",
      label: deadlineLabel,
      inferred: isInferred("deadline"),
      flash: shouldFlash("deadline") || shouldFlash("deliver_by"),
    });
  }

  if (intent.fit) {
    chips.push({
      field: "fit",
      label: `Form: ${FIT_LABELS[intent.fit]}`,
      inferred: isInferred("fit"),
      flash: shouldFlash("fit"),
    });
  }

  chips.push({
    field: "profile_mode",
    label: intent.profile_mode === "temp" ? "Hồ sơ tạm" : "Số đo: hồ sơ của tôi",
    inferred: isInferred("profile_mode"),
    flash: shouldFlash("profile_mode"),
  });

  return (
    <section
      aria-label="Điều kiện đang lọc"
      className="rounded-2xl border border-slate-200/80 bg-white p-3.5 shadow-sm"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xs font-bold uppercase tracking-wide text-slate-500">
          Điều kiện đang lọc
        </h2>
        <span className="text-xs text-slate-500">Chạm chip để sửa nhanh</span>
      </div>

      <div className="mt-2.5 flex flex-wrap gap-2">
        {chips.map((chip) => {
          const isActive = editing === chip.field;
          const displayLabel = chip.inferred ? `${chip.label} (gợi ý)` : chip.label;
          return (
            <button
              key={`${chip.field}-${chip.flash ? flashVersion : 0}`}
              type="button"
              disabled={isBusy}
              onClick={() => openEditor(chip.field)}
              aria-expanded={isActive}
              className={`inline-flex min-h-[44px] items-center gap-1.5 rounded-full border px-3.5 py-2 text-sm font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-60 ${
                chip.flash ? "chip-flash" : ""
              } ${
                isActive
                  ? "border-teal-700 bg-teal-700 text-white"
                  : chip.inferred
                    ? "border-dashed border-teal-400 bg-teal-50/80 text-teal-900 hover:bg-teal-100"
                    : "border-teal-200 bg-teal-50 text-teal-900 hover:bg-teal-100"
              }`}
            >
              <span>{displayLabel}</span>
              <svg
                aria-hidden="true"
                viewBox="0 0 20 20"
                fill="currentColor"
                className="h-4 w-4 opacity-70"
              >
                <path
                  fillRule="evenodd"
                  d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
                  clipRule="evenodd"
                />
              </svg>
            </button>
          );
        })}
      </div>

      {/* Bộ sửa nhanh khi chạm vào một chip */}
      {editing === "category" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Chọn danh mục</span>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-200/60 hover:text-slate-900"
            >
              Đóng
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {CATEGORY_OPTIONS.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => applyUpdate({ category: cat }, "category")}
                className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-semibold ${
                  intent.category === cat
                    ? "border-teal-700 bg-teal-700 text-white"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
                }`}
              >
                {CATEGORY_LABELS[cat]}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {editing === "color" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Chọn màu sắc</span>
            <button
              type="button"
              onClick={() => applyUpdate({ color: null }, "color")}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
            >
              Bỏ lọc màu
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {COLOR_OPTIONS.map((col) => (
              <button
                key={col}
                type="button"
                onClick={() => applyUpdate({ color: col }, "color")}
                className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-semibold ${
                  intent.color === col
                    ? "border-teal-700 bg-teal-700 text-white"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
                }`}
              >
                {COLOR_LABELS[col]}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {editing === "budget_max_vnd" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Trần tổng tiền cả ship (VND)</span>
            <button
              type="button"
              onClick={() => applyUpdate({ budget_max_vnd: null }, "budget_max_vnd")}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
            >
              Bỏ ngân sách
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {BUDGET_PRESETS.map((val) => (
              <button
                key={val}
                type="button"
                onClick={() => applyUpdate({ budget_max_vnd: val }, "budget_max_vnd")}
                className={`inline-flex min-h-[44px] items-center rounded-lg border px-3 py-2 text-xs font-semibold ${
                  intent.budget_max_vnd === val
                    ? "border-teal-700 bg-teal-700 text-white"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
                }`}
              >
                {formatVnd(val)}
              </button>
            ))}
          </div>
          <form
            className="mt-2.5 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = Number.parseInt(budgetDraft.replace(/\D/g, ""), 10);
              if (!Number.isNaN(parsed) && parsed > 0) {
                applyUpdate({ budget_max_vnd: parsed }, "budget_max_vnd");
              }
            }}
          >
            <input
              type="number"
              inputMode="numeric"
              min={50000}
              step={10000}
              value={budgetDraft}
              onChange={(e) => setBudgetDraft(e.target.value)}
              placeholder="Ví dụ: 550000"
              aria-label="Nhập trần ngân sách bằng VND"
              className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
            <button
              type="submit"
              className="min-h-[44px] shrink-0 rounded-xl bg-teal-700 px-4 text-sm font-bold text-white hover:bg-teal-800"
            >
              Áp dụng
            </button>
          </form>
        </div>
      ) : null}

      {editing === "deadline" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Hạn cuối nhận hàng</span>
            <button
              type="button"
              onClick={() => applyUpdate({ deadline: null, deliver_by: null }, "deadline")}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
            >
              Bỏ hạn giao
            </button>
          </div>
          <form
            className="mt-2 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (dateDraft) {
                applyUpdate(
                  {
                    deadline: {
                      kind: "date",
                      weekday: null,
                      inclusive: true,
                      date: dateDraft,
                      days: null,
                    },
                    deliver_by: dateDraft,
                  },
                  "deadline",
                );
              }
            }}
          >
            <input
              type="date"
              value={dateDraft}
              onChange={(e) => setDateDraft(e.target.value)}
              aria-label="Chọn ngày cuối nhận hàng"
              className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
            <button
              type="submit"
              disabled={!dateDraft}
              className="min-h-[44px] shrink-0 rounded-xl bg-teal-700 px-4 text-sm font-bold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              Áp dụng
            </button>
          </form>
        </div>
      ) : null}

      {editing === "fit" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Form áo</span>
            <button
              type="button"
              onClick={() => applyUpdate({ fit: null }, "fit")}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
            >
              Theo hồ sơ
            </button>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {FIT_OPTIONS.map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => applyUpdate({ fit: f }, "fit")}
                className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-semibold ${
                  intent.fit === f
                    ? "border-teal-700 bg-teal-700 text-white"
                    : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
                }`}
              >
                {FIT_LABELS[f]}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {editing === "profile_mode" ? (
        <div className="mt-3 rounded-xl border border-teal-200 bg-slate-50 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700">Dùng số đo của ai?</span>
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-200/60 hover:text-slate-900"
            >
              Đóng
            </button>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => applyUpdate({ profile_mode: "self" }, "profile_mode")}
              className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-semibold ${
                intent.profile_mode === "self"
                  ? "border-teal-700 bg-teal-700 text-white"
                  : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
              }`}
            >
              Hồ sơ của tôi
            </button>
            <button
              type="button"
              onClick={() => applyUpdate({ profile_mode: "temp" }, "profile_mode")}
              className={`min-h-[44px] rounded-xl border px-3 py-2 text-sm font-semibold ${
                intent.profile_mode === "temp"
                  ? "border-teal-700 bg-teal-700 text-white"
                  : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
              }`}
            >
              Mua cho người khác (tạm)
            </button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
