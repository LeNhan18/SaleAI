"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  deleteProfile,
  getAnonId,
  getProfile,
  resetAnonId,
  saveProfile,
  type Fit,
  type Profile,
} from "@/lib/api";
import { ErrorState } from "@/components/ErrorState";
import { LoadingState } from "@/components/LoadingState";
import { SaleMascot } from "@/components/SaleMascot";
import { FIT_LABELS } from "@/lib/labels";

type FormFields = {
  chest_cm: string;
  waist_cm: string;
  shoulder_cm: string;
  height_cm: string;
  weight_kg: string;
  fit_pref: Fit;
  region: string;
  default_budget_vnd: string;
};

const EMPTY_FORM: FormFields = {
  chest_cm: "",
  waist_cm: "",
  shoulder_cm: "",
  height_cm: "",
  weight_kg: "",
  fit_pref: "regular",
  region: "TP.HCM",
  default_budget_vnd: "",
};

const FIT_OPTIONS: Fit[] = ["om", "regular", "rong"];

function toNumberOrNull(raw: string): number | null {
  const cleaned = raw.trim().replace(",", ".");
  if (!cleaned) return null;
  const num = Number(cleaned);
  return Number.isFinite(num) && num > 0 ? num : null;
}

function toIntOrNull(raw: string): number | null {
  const digits = raw.replace(/\D/g, "");
  if (!digits) return null;
  const num = Number.parseInt(digits, 10);
  return Number.isFinite(num) && num > 0 ? num : null;
}

function profileToForm(profile: Profile | null): FormFields {
  if (!profile) return EMPTY_FORM;
  return {
    chest_cm: profile.measurements.chest_cm !== null ? String(profile.measurements.chest_cm) : "",
    waist_cm: profile.measurements.waist_cm !== null ? String(profile.measurements.waist_cm) : "",
    shoulder_cm:
      profile.measurements.shoulder_cm !== null ? String(profile.measurements.shoulder_cm) : "",
    height_cm:
      profile.measurements.height_cm !== null ? String(profile.measurements.height_cm) : "",
    weight_kg:
      profile.measurements.weight_kg !== null ? String(profile.measurements.weight_kg) : "",
    fit_pref: profile.fit_pref ?? "regular",
    region: profile.region ?? "",
    default_budget_vnd:
      profile.default_budget_vnd !== null ? String(profile.default_budget_vnd) : "",
  };
}

export default function ProfilePage() {
  const [form, setForm] = useState<FormFields>(EMPTY_FORM);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [notice, setNotice] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const anonId = getAnonId();
      const existing = await getProfile(anonId);
      setForm(profileToForm(existing));
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Không tải được hồ sơ lúc này. Bạn kiểm tra mạng rồi thử lại nhé.";
      setLoadError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleSave(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSaving(true);
    setNotice(null);
    try {
      const anonId = getAnonId();
      const payload: Profile = {
        anon_id: anonId,
        measurements: {
          chest_cm: toNumberOrNull(form.chest_cm),
          waist_cm: toNumberOrNull(form.waist_cm),
          shoulder_cm: toNumberOrNull(form.shoulder_cm),
          height_cm: toNumberOrNull(form.height_cm),
          weight_kg: toNumberOrNull(form.weight_kg),
        },
        fit_pref: form.fit_pref,
        region: form.region.trim() || null,
        default_budget_vnd: toIntOrNull(form.default_budget_vnd),
        updated_at: null,
      };
      const saved = await saveProfile(payload);
      setForm(profileToForm(saved));
      setNotice({ kind: "success", text: "Đã lưu hồ sơ số đo của bạn." });
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : "Chưa lưu được hồ sơ, bạn thử lại nhé.";
      setNotice({ kind: "error", text: msg });
    } finally {
      setSaving(false);
    }
  }

  async function handleConfirmDelete() {
    setDeleting(true);
    setNotice(null);
    try {
      const anonId = getAnonId();
      await deleteProfile(anonId);
      resetAnonId();
      setForm(EMPTY_FORM);
      setConfirmDelete(false);
      setNotice({
        kind: "success",
        text: "Đã xoá toàn bộ dữ liệu hồ sơ và tạo mã phiên mới.",
      });
    } catch (err) {
      const msg =
        err instanceof ApiError ? err.message : "Chưa xoá được dữ liệu lúc này, bạn thử lại nhé.";
      setNotice({ kind: "error", text: msg });
    } finally {
      setDeleting(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <LoadingState title="Đang tải hồ sơ số đo…" />
      </div>
    );
  }

  if (loadError) {
    return (
      <div className="space-y-4">
        <ErrorState message={loadError} onRetry={() => void load()} />
      </div>
    );
  }

  return (
    <div className="space-y-4 pb-8">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-extrabold text-slate-900">Hồ sơ số đo của tôi</h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Dùng để so trực tiếp với bảng size từng shop, không đoán theo S/M/L chung.
          </p>
        </div>
        <Link
          href="/"
          className="inline-flex min-h-[44px] shrink-0 items-center rounded-xl border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          Về tìm đồ
        </Link>
      </div>

      {/* Hướng dẫn đo ngắn bằng chữ */}
      <section className="flex items-start gap-3 rounded-2xl border border-teal-200 bg-teal-50/60 p-4 text-sm text-teal-950">
        <SaleMascot mood={notice?.kind === "success" ? "celebrate" : "happy"} size="sm" />
        <div className="min-w-0 flex-1">
          <h2 className="font-bold text-teal-900">Hướng dẫn tự đo nhanh (đo sát cơ thể)</h2>
          <ul className="mt-1.5 space-y-1 text-slate-700">
            <li>• <strong>Vòng ngực:</strong> quấn thước dây ngang phần nở nhất của ngực, thở bình thường.</li>
            <li>• <strong>Vòng eo:</strong> đo ngang chỗ nhỏ nhất trên rốn khoảng 2cm.</li>
            <li>• <strong>Rộng vai:</strong> đo thẳng phía sau từ đầu xương vai trái sang đầu xương vai phải.</li>
          </ul>
        </div>
      </section>

      {notice ? (
        <div
          role={notice.kind === "error" ? "alert" : "status"}
          className={`rounded-2xl border px-4 py-3 text-sm font-semibold ${
            notice.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-200 bg-rose-50 text-rose-900"
          }`}
        >
          {notice.text}
        </div>
      ) : null}

      <form
        onSubmit={(e) => void handleSave(e)}
        className="space-y-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
      >
        <div>
          <h2 className="text-sm font-bold uppercase tracking-wide text-slate-500">
            Số đo cơ thể
          </h2>
          <div className="mt-2.5 grid grid-cols-2 gap-3">
            <label className="block">
              <span className="text-sm font-semibold text-slate-800">Ngực (cm)</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.5"
                min={50}
                max={200}
                value={form.chest_cm}
                onChange={(e) => setForm((f) => ({ ...f, chest_cm: e.target.value }))}
                placeholder="92"
                className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-sm font-semibold text-slate-800">Eo (cm)</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.5"
                min={40}
                max={180}
                value={form.waist_cm}
                onChange={(e) => setForm((f) => ({ ...f, waist_cm: e.target.value }))}
                placeholder="78"
                className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-sm font-semibold text-slate-800">Vai (cm)</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.5"
                min={30}
                max={70}
                value={form.shoulder_cm}
                onChange={(e) => setForm((f) => ({ ...f, shoulder_cm: e.target.value }))}
                placeholder="44"
                className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-sm font-semibold text-slate-800">Chiều cao (cm)</span>
              <input
                type="number"
                inputMode="decimal"
                step="1"
                min={100}
                max={230}
                value={form.height_cm}
                onChange={(e) => setForm((f) => ({ ...f, height_cm: e.target.value }))}
                placeholder="172"
                className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
              />
            </label>

            <label className="col-span-2 block">
              <span className="text-sm font-semibold text-slate-800">Cân nặng (kg)</span>
              <input
                type="number"
                inputMode="decimal"
                step="0.5"
                min={25}
                max={200}
                value={form.weight_kg}
                onChange={(e) => setForm((f) => ({ ...f, weight_kg: e.target.value }))}
                placeholder="65"
                className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
              />
            </label>
          </div>
        </div>

        {/* Form áo */}
        <div>
          <span className="text-sm font-semibold text-slate-800">Form áo ưa thích</span>
          <div className="mt-1.5 grid grid-cols-3 gap-2">
            {FIT_OPTIONS.map((fit) => (
              <button
                key={fit}
                type="button"
                onClick={() => setForm((f) => ({ ...f, fit_pref: fit }))}
                aria-pressed={form.fit_pref === fit}
                className={`min-h-[44px] rounded-xl border px-2 py-2 text-xs font-bold transition ${
                  form.fit_pref === fit
                    ? "border-teal-700 bg-teal-700 text-white"
                    : "border-slate-300 bg-white text-slate-700 hover:bg-teal-50"
                }`}
              >
                {FIT_LABELS[fit]}
              </button>
            ))}
          </div>
        </div>

        {/* Khu vực & Ngân sách mặc định */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="text-sm font-semibold text-slate-800">Khu vực nhận hàng</span>
            <input
              type="text"
              value={form.region}
              onChange={(e) => setForm((f) => ({ ...f, region: e.target.value }))}
              placeholder="TP.HCM"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
            />
          </label>

          <label className="block">
            <span className="text-sm font-semibold text-slate-800">
              Ngân sách mặc định (VND)
            </span>
            <input
              type="number"
              inputMode="numeric"
              step={10000}
              min={50000}
              value={form.default_budget_vnd}
              onChange={(e) => setForm((f) => ({ ...f, default_budget_vnd: e.target.value }))}
              placeholder="500000"
              className="mt-1 min-h-[44px] w-full rounded-xl border border-slate-300 bg-slate-50 px-3 text-base text-slate-900 focus:border-teal-600 focus:bg-white focus:outline-none"
            />
          </label>
        </div>

        <button
          type="submit"
          disabled={saving}
          className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 py-3 text-base font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:opacity-60"
        >
          {saving ? "Đang lưu…" : "Lưu hồ sơ số đo"}
        </button>
      </form>

      {/* Xoá toàn bộ dữ liệu */}
      <section className="rounded-2xl border border-rose-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-bold text-rose-900">Quyền riêng tư &amp; dữ liệu</h2>
        <p className="mt-1 text-sm text-slate-600">
          SaleAI không yêu cầu đăng ký tài khoản. Bạn có thể xoá toàn bộ số đo đã lưu bất kỳ lúc
          nào.
        </p>

        {!confirmDelete ? (
          <button
            type="button"
            onClick={() => setConfirmDelete(true)}
            className="mt-3 inline-flex min-h-[44px] w-full items-center justify-center rounded-xl border border-rose-300 bg-rose-50 px-4 py-2.5 text-sm font-bold text-rose-800 transition hover:bg-rose-100"
          >
            Xoá toàn bộ dữ liệu
          </button>
        ) : (
          <div className="mt-3 rounded-xl border border-rose-300 bg-rose-50 p-3">
            <p className="text-sm font-semibold text-rose-950">
              Bạn chắc chắn muốn xoá toàn bộ số đo và mã phiên hiện tại?
            </p>
            <div className="mt-2.5 grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={deleting}
                onClick={() => void handleConfirmDelete()}
                className="min-h-[44px] rounded-xl bg-rose-700 px-3 py-2 text-sm font-bold text-white hover:bg-rose-800 disabled:opacity-60"
              >
                {deleting ? "Đang xoá…" : "Xác nhận xoá"}
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmDelete(false)}
                className="min-h-[44px] rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50"
              >
                Huỷ
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
