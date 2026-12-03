"use client";

import { useEffect, useId, useRef, useState } from "react";
import { ApiError, ocrSizeChart, type SizeChart } from "@/lib/api";

export type SizeChartOcrCardProps = {
  defaultExpanded?: boolean;
};

type MeasureType = SizeChart["measure_type"];

type OcrErrorState = {
  text: string;
  canRetry: boolean;
};

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set(["image/png", "image/jpeg"]);

const MEASURE_TYPE_OPTIONS: Array<{
  value: MeasureType;
  label: string;
  hint: string;
}> = [
  {
    value: "garment",
    label: "Số đo áo (garment)",
    hint: "Đo trực tiếp trên sản phẩm",
  },
  {
    value: "body",
    label: "Số đo cơ thể (body)",
    hint: "Vòng ngực, eo người mặc",
  },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

function formatCmCell(value: number | null): string {
  return value === null ? "—" : String(value);
}

function mapOcrError(err: unknown): OcrErrorState {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 404:
        return {
          text: "Tính năng đọc ảnh bảng size (OCR) hiện chưa bật trên máy chủ này. Bạn có thể tự xem bảng size của shop hoặc thử lại khi bật OCR.",
          canRetry: false,
        };
      case 413:
        return {
          text: "Ảnh vượt quá 5MB. Bạn chọn ảnh nhẹ hơn hoặc cắt gọn phần bảng size rồi thử lại nhé.",
          canRetry: false,
        };
      case 422: {
        const detail = err.message.trim();
        const isGeneric =
          !detail || detail === "Chưa xử lý được yêu cầu, bạn thử lại nhé.";
        return {
          text: isGeneric
            ? "Ảnh chưa rõ bảng size hoặc sai định dạng PNG/JPEG. Bạn chụp rõ hơn và cắt gọn đúng bảng size nhé."
            : detail,
          canRetry: true,
        };
      }
      case 429:
        return {
          text: "Bạn thao tác hơi nhanh. Vui lòng chờ khoảng 10 giây rồi thử đọc ảnh lại nhé.",
          canRetry: true,
        };
      case 502:
        return {
          text: "Bộ đọc ảnh đang quá tải hoặc tạm bận. Bạn thử lại sau vài giây nhé.",
          canRetry: true,
        };
      case 504:
        return {
          text: "Đọc ảnh mất quá nhiều thời gian. Bạn cắt ảnh gọn phần bảng size hoặc thử lại sau nhé.",
          canRetry: true,
        };
      case 0:
        return {
          text: "Không kết nối được máy chủ. Bạn kiểm tra mạng rồi thử lại nhé.",
          canRetry: true,
        };
      default:
        return {
          text: err.message || "Chưa đọc được ảnh bảng size lúc này. Bạn thử lại nhé.",
          canRetry: true,
        };
    }
  }
  return {
    text: "Chưa đọc được ảnh bảng size lúc này. Bạn thử lại nhé.",
    canRetry: true,
  };
}

export function SizeChartOcrCard({ defaultExpanded = false }: SizeChartOcrCardProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [measureType, setMeasureType] = useState<MeasureType | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<OcrErrorState | null>(null);
  const [result, setResult] = useState<SizeChart | null>(null);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const requestSeqRef = useRef(0);
  const mountedRef = useRef(true);

  const panelId = useId();
  const inputId = useId();

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Ảnh chỉ giữ trong RAM/state; ObjectURL được thu hồi ngay khi đổi ảnh hoặc unmount.
  useEffect(() => {
    if (!selectedFile) {
      setPreviewUrl(null);
      return;
    }
    const objectUrl = URL.createObjectURL(selectedFile);
    setPreviewUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
    };
  }, [selectedFile]);

  function clearSelectedFile() {
    requestSeqRef.current += 1;
    setSelectedFile(null);
    setResult(null);
    setError(null);
    setSubmitting(false);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0] ?? null;
    requestSeqRef.current += 1;
    setResult(null);
    setSubmitting(false);

    if (!file) {
      return;
    }

    const mime = file.type.toLowerCase();
    if (!ALLOWED_MIME_TYPES.has(mime)) {
      setSelectedFile(null);
      setError({
        text: "Chỉ nhận ảnh định dạng PNG hoặc JPEG. Bạn chọn lại ảnh giúp mình nhé.",
        canRetry: false,
      });
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      return;
    }

    if (file.size <= 0) {
      setSelectedFile(null);
      setError({
        text: "Tệp ảnh đang trống. Bạn chọn ảnh bảng size khác nhé.",
        canRetry: false,
      });
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      return;
    }

    if (file.size > MAX_IMAGE_BYTES) {
      setSelectedFile(null);
      setError({
        text: "Ảnh vượt quá 5MB. Bạn chọn ảnh nhẹ hơn hoặc cắt gọn phần bảng size nhé.",
        canRetry: false,
      });
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      return;
    }

    setError(null);
    setSelectedFile(file);
  }

  async function runOcr() {
    if (!selectedFile) {
      setError({
        text: "Bạn chọn ảnh bảng size (PNG hoặc JPEG, tối đa 5MB) trước nhé.",
        canRetry: false,
      });
      return;
    }
    if (!measureType) {
      setError({
        text: "Bạn chọn loại số đo (số đo áo hoặc số đo cơ thể) trước khi đọc ảnh nhé.",
        canRetry: false,
      });
      return;
    }

    const seq = requestSeqRef.current + 1;
    requestSeqRef.current = seq;
    setSubmitting(true);
    setError(null);
    setResult(null);

    try {
      const chart = await ocrSizeChart(selectedFile, measureType);
      if (!mountedRef.current || requestSeqRef.current !== seq) {
        return;
      }
      setResult(chart);
    } catch (err) {
      if (!mountedRef.current || requestSeqRef.current !== seq) {
        return;
      }
      setError(mapOcrError(err));
    } finally {
      if (mountedRef.current && requestSeqRef.current === seq) {
        setSubmitting(false);
      }
    }
  }

  return (
    <section
      aria-label="Đọc ảnh bảng size bằng OCR"
      className="rounded-2xl border border-slate-200 bg-white shadow-sm"
    >
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        aria-expanded={expanded}
        aria-controls={panelId}
        className="flex min-h-[56px] w-full items-center justify-between gap-3 rounded-2xl px-4 py-3 text-left transition hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
      >
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-bold text-slate-900">Đọc ảnh bảng size (OCR)</h2>
            <span className="rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-bold text-teal-800">
              Tuỳ chọn
            </span>
          </div>
          <p className="mt-0.5 text-xs text-slate-600">
            Tải ảnh bảng size của shop để tách sẵn các cột ngực, vai, dài, eo.
          </p>
        </div>

        <span className="inline-flex min-h-[44px] min-w-[44px] shrink-0 items-center justify-center rounded-xl text-slate-600">
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            className={`h-5 w-5 transition-transform ${expanded ? "rotate-180" : ""}`}
          >
            <path d="m6 9 6 6 6-6" />
          </svg>
        </span>
      </button>

      {expanded ? (
        <div id={panelId} className="space-y-4 border-t border-slate-100 px-4 pb-4 pt-3">
          {/* Bước 1: Chọn ảnh */}
          <div>
            <span className="block text-sm font-semibold text-slate-800">
              1. Chọn ảnh bảng size <span className="font-normal text-slate-500">(PNG/JPEG ≤ 5MB)</span>
            </span>

            <div className="mt-2 flex flex-wrap gap-2">
              <input
                ref={fileInputRef}
                id={inputId}
                type="file"
                accept="image/png,image/jpeg"
                onChange={handleFileChange}
                disabled={submitting}
                className="peer sr-only"
              />

              <label
                htmlFor={inputId}
                className={`inline-flex min-h-[44px] flex-1 cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-teal-400 bg-teal-50/50 px-4 py-2.5 text-sm font-bold text-teal-900 transition hover:bg-teal-50 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-teal-700 ${
                  submitting ? "pointer-events-none opacity-60" : ""
                }`}
              >
                <svg
                  aria-hidden="true"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  className="h-4 w-4 shrink-0"
                >
                  <rect width="18" height="18" x="3" y="3" rx="2" ry="2" />
                  <circle cx="9" cy="9" r="2" />
                  <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21" />
                </svg>
                <span>{selectedFile ? "Đổi ảnh khác" : "Chọn ảnh bảng size"}</span>
              </label>

              {selectedFile ? (
                <button
                  type="button"
                  onClick={clearSelectedFile}
                  disabled={submitting}
                  className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-slate-300 bg-white px-3.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
                >
                  Xoá ảnh
                </button>
              ) : null}
            </div>

            {selectedFile && previewUrl ? (
              <div className="mt-2.5 rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewUrl}
                  alt="Xem trước ảnh bảng size đã chọn"
                  className="max-h-48 w-full rounded-lg bg-white object-contain"
                />
                <div className="mt-2 flex items-center justify-between gap-2 text-xs text-slate-600">
                  <span className="truncate font-medium text-slate-800">{selectedFile.name}</span>
                  <span className="shrink-0 tabular-nums">{formatBytes(selectedFile.size)}</span>
                </div>
              </div>
            ) : null}
          </div>

          {/* Bước 2: Loại số đo bắt buộc */}
          <div>
            <span className="block text-sm font-semibold text-slate-800">
              2. Loại số đo trên bảng ảnh <span className="text-rose-700">*</span>
            </span>
            <p className="mt-0.5 text-xs text-slate-600">
              Chọn đúng loại shop ghi trên ảnh để không nhầm số đo áo với số đo cơ thể.
            </p>
            <div className="mt-2 grid grid-cols-1 gap-2 min-[360px]:grid-cols-2">
              {MEASURE_TYPE_OPTIONS.map((option) => {
                const active = measureType === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    disabled={submitting}
                    aria-pressed={active}
                    onClick={() => {
                      setMeasureType(option.value);
                      setError((prev) =>
                        prev?.text.includes("loại số đo") ? null : prev,
                      );
                    }}
                    className={`flex min-h-[52px] flex-col items-start justify-center rounded-xl border px-3 py-2 text-left transition disabled:opacity-60 ${
                      active
                        ? "border-teal-700 bg-teal-700 text-white"
                        : "border-slate-300 bg-white text-slate-800 hover:bg-teal-50"
                    }`}
                  >
                    <span className="text-xs font-bold leading-snug">{option.label}</span>
                    <span
                      className={`mt-0.5 text-[11px] leading-tight ${
                        active ? "text-teal-50" : "text-slate-500"
                      }`}
                    >
                      {option.hint}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Nút đọc OCR */}
          <div className="space-y-1.5">
            <button
              type="button"
              disabled={submitting}
              onClick={() => void runOcr()}
              className="inline-flex min-h-[48px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 py-3 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 active:bg-teal-900 disabled:opacity-60"
            >
              {submitting ? "Đang đọc bảng size…" : "Đọc bảng size từ ảnh"}
            </button>
            <p className="text-xs text-slate-500">
              Ảnh chỉ giữ tạm trong bộ nhớ để đọc bảng size, không lưu xuống thiết bị hay máy chủ.
            </p>
          </div>

          {/* Thông báo lỗi thân thiện */}
          {error ? (
            <div
              role="alert"
              className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
            >
              <p className="font-semibold leading-relaxed">{error.text}</p>
              {error.canRetry && selectedFile && measureType ? (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => void runOcr()}
                  className="mt-2.5 inline-flex min-h-[44px] items-center justify-center rounded-xl border border-amber-400 bg-white px-4 text-xs font-bold text-amber-950 transition hover:bg-amber-100 disabled:opacity-50"
                >
                  Thử đọc lại
                </button>
              ) : null}
            </div>
          ) : null}

          {/* Bảng SizeChart trả về từ backend */}
          {result ? (
            <div className="space-y-2 rounded-xl border border-emerald-200 bg-emerald-50/40 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-emerald-950">Bảng size đã đọc</h3>
                <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-bold text-emerald-900">
                  {result.measure_type === "garment"
                    ? "Số đo áo (garment)"
                    : "Số đo cơ thể (body)"}
                </span>
              </div>

              {result.rows.length > 0 ? (
                <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white">
                  <table className="w-full min-w-[310px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                        <th scope="col" className="px-2.5 py-2 font-bold">
                          Size
                        </th>
                        <th scope="col" className="px-2 py-2 text-right font-bold">
                          Ngực
                        </th>
                        <th scope="col" className="px-2 py-2 text-right font-bold">
                          Vai
                        </th>
                        <th scope="col" className="px-2 py-2 text-right font-bold">
                          Dài
                        </th>
                        <th scope="col" className="px-2.5 py-2 text-right font-bold">
                          Eo
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.rows.map((row, idx) => (
                        <tr
                          key={`${row.size}-${idx}`}
                          className="border-b border-slate-100 last:border-b-0 odd:bg-white even:bg-slate-50/60"
                        >
                          <th scope="row" className="px-2.5 py-2 font-bold text-slate-900">
                            {row.size}
                          </th>
                          <td className="px-2 py-2 text-right tabular-nums text-slate-800">
                            {formatCmCell(row.chest_cm)}
                          </td>
                          <td className="px-2 py-2 text-right tabular-nums text-slate-800">
                            {formatCmCell(row.shoulder_cm)}
                          </td>
                          <td className="px-2 py-2 text-right tabular-nums text-slate-800">
                            {formatCmCell(row.length_cm)}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums text-slate-800">
                            {formatCmCell(row.waist_cm)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-slate-700">
                  Chưa trích xuất được dòng size nào từ ảnh này.
                </p>
              )}

              <p className="text-[11px] text-slate-600">
                Đơn vị: cm (dấu “—” là cột bảng không ghi). Bạn đối chiếu nhanh lại với ảnh gốc
                trước khi chọn size nhé.
              </p>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
