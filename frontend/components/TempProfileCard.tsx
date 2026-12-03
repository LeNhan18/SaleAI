"use client";

import { useRef, useState } from "react";
import type { Fit, Profile } from "@/lib/api";
import { generateUuidV4, isValidUuidV4 } from "@/lib/anon";
import { FIT_LABELS } from "@/lib/labels";

export type TempProfileCardProps = {
  value: Profile | null;
  isBusy: boolean;
  onApply: (tempProfile: Profile) => void;
};

const FIT_OPTIONS: Fit[] = ["om", "regular", "rong"];

function toNumOrNull(raw: string): number | null {
  const cleaned = raw.trim().replace(",", ".");
  if (!cleaned) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) && n > 0 ? n : null;
}

export function TempProfileCard({ value, isBusy, onApply }: TempProfileCardProps) {
  const [chest, setChest] = useState(
    value?.measurements.chest_cm !== null && value?.measurements.chest_cm !== undefined
      ? String(value.measurements.chest_cm)
      : "",
  );
  const [shoulder, setShoulder] = useState(
    value?.measurements.shoulder_cm !== null && value?.measurements.shoulder_cm !== undefined
      ? String(value.measurements.shoulder_cm)
      : "",
  );
  const [height, setHeight] = useState(
    value?.measurements.height_cm !== null && value?.measurements.height_cm !== undefined
      ? String(value.measurements.height_cm)
      : "",
  );
  const [weight, setWeight] = useState(
    value?.measurements.weight_kg !== null && value?.measurements.weight_kg !== undefined
      ? String(value.measurements.weight_kg)
      : "",
  );
  const [fit, setFit] = useState<Fit>(value?.fit_pref ?? "regular");
  const tempIdRef = useRef<string | null>(
    value?.anon_id && isValidUuidV4(value.anon_id) ? value.anon_id : null,
  );

  const hasChest = toNumOrNull(chest) !== null;
  const hasShoulder = toNumOrNull(shoulder) !== null;

  const readiness =
    hasChest && hasShoulder
      ? {
          tone: "border-emerald-200 bg-emerald-50 text-emerald-900",
          label: "Đủ thông tin chính",
          text: "Đã có ngực, vai và form áo — đủ để đối chiếu bảng size từng shop.",
        }
      : hasChest
        ? {
            tone: "border-teal-200 bg-teal-50 text-teal-950",
            label: "Đủ đối chiếu cơ bản",
            text: "Đã có vòng ngực và form áo. Nhập thêm rộng vai để lọc sát hơn nếu có số đo.",
          }
        : {
            tone: "border-amber-300 bg-white/80 text-amber-950",
            label: "Nên thêm vòng ngực",
            text: "Nhập vòng ngực (cm) để đối chiếu bảng size từng shop thay vì báo chưa xác minh.",
          };

  function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const anonId =
      value?.anon_id && isValidUuidV4(value.anon_id)
        ? value.anon_id
        : (tempIdRef.current ??= generateUuidV4());

    const temp: Profile = {
      anon_id: anonId,
      measurements: {
        chest_cm: toNumOrNull(chest),
        waist_cm: null,
        shoulder_cm: toNumOrNull(shoulder),
        height_cm: toNumOrNull(height),
        weight_kg: toNumOrNull(weight),
      },
      fit_pref: fit,
      region: value?.region ?? "TP.HCM",
      default_budget_vnd: null,
      updated_at: null,
    };
    onApply(temp);
  }

  return (
    <section
      aria-label="Hồ sơ số đo tạm"
      className="rounded-2xl border border-amber-300 bg-amber-50/70 p-4 shadow-sm"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-amber-950">Số đo tạm (mua cho người khác)</h2>
          <p className="mt-0.5 text-xs text-amber-900">
            Chỉ dùng cho lần tìm này, không ghi đè hồ sơ của bạn.
          </p>
        </div>
      </div>

      <div className={`mt-2.5 rounded-xl border px-3 py-2 text-xs ${readiness.tone}`}>
        <span className="font-bold">{readiness.label}: </span>
        <span>{readiness.text}</span>
      </div>

      <form onSubmit={handleSubmit} className="mt-3 space-y-2.5">
        <div className="grid grid-cols-2 gap-2">
          <label className="block">
            <span className="text-xs font-semibold text-slate-800">Ngực (cm)</span>
            <input
              type="number"
              inputMode="decimal"
              step="0.5"
              min={50}
              max={200}
              value={chest}
              onChange={(e) => setChest(e.target.value)}
              placeholder="vd: 88"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-amber-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-800">Vai (cm)</span>
            <input
              type="number"
              inputMode="decimal"
              step="0.5"
              min={30}
              max={70}
              value={shoulder}
              onChange={(e) => setShoulder(e.target.value)}
              placeholder="vd: 42"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-amber-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-800">Cao (cm)</span>
            <input
              type="number"
              inputMode="decimal"
              step="1"
              min={100}
              max={230}
              value={height}
              onChange={(e) => setHeight(e.target.value)}
              placeholder="vd: 168"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-amber-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="text-xs font-semibold text-slate-800">Nặng (kg)</span>
            <input
              type="number"
              inputMode="decimal"
              step="0.5"
              min={25}
              max={200}
              value={weight}
              onChange={(e) => setWeight(e.target.value)}
              placeholder="vd: 58"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-amber-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none"
            />
          </label>
        </div>

        <div className="grid grid-cols-3 gap-1.5">
          {FIT_OPTIONS.map((f) => (
            <button
              key={f}
              type="button"
              aria-pressed={fit === f}
              onClick={() => setFit(f)}
              className={`min-h-[44px] rounded-xl border px-2 text-xs font-bold transition ${
                fit === f
                  ? "border-teal-700 bg-teal-700 text-white"
                  : "border-amber-300 bg-white text-slate-700 hover:bg-amber-100"
              }`}
            >
              {FIT_LABELS[f]}
            </button>
          ))}
        </div>

        <button
          type="submit"
          disabled={isBusy}
          className="inline-flex min-h-[44px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 text-sm font-bold text-white shadow-sm hover:bg-teal-800 disabled:opacity-50"
        >
          Áp dụng số đo tạm &amp; tìm lại
        </button>
      </form>
    </section>
  );
}
