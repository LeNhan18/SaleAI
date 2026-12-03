"use client";

import { useEffect, useState } from "react";
import {
  ApiError,
  formatVnd,
  prepareMarketplaces,
  type Marketplace,
  type MarketplaceCandidateInput,
  type MarketplacePrepareResponse,
  type ShoppingIntent,
} from "@/lib/api";

export type MarketplaceHelperProps = {
  intent: ShoppingIntent;
};

type CandidateDraft = {
  id: number;
  url: string;
  priceText: string;
  shipText: string;
};

const MAX_CANDIDATES = 5;

const INITIAL_DRAFT: CandidateDraft = { id: 1, url: "", priceText: "", shipText: "" };

function parseVndInput(raw: string): number | null {
  const digits = raw.replace(/\D/g, "");
  if (!digits) return null;
  const parsed = Number.parseInt(digits, 10);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
}

function marketplaceLabel(mp: Marketplace): string {
  return mp === "shopee" ? "Shopee" : "TikTok Shop";
}

function isSafeHttpsUrl(url: string): boolean {
  return url.startsWith("https://");
}

export function MarketplaceHelper({ intent }: MarketplaceHelperProps) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<MarketplacePrepareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [drafts, setDrafts] = useState<CandidateDraft[]>([INITIAL_DRAFT]);

  useEffect(() => {
    if (!open) return;
    let active = true;
    setLoading(true);
    setError(null);
    void prepareMarketplaces({
      category: intent.category,
      color: intent.color,
      budget_max_vnd: intent.budget_max_vnd,
      candidates: [],
    })
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (!active) return;
        const msg =
          err instanceof ApiError
            ? err.message
            : "Chưa chuẩn bị được lối vào Shopee/TikTok Shop lúc này.";
        setError(msg);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [open, intent.category, intent.color, intent.budget_max_vnd]);

  async function handleCopySearchTerm(term: string) {
    if (!term || typeof navigator === "undefined" || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(term);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Bỏ qua nếu trình duyệt chặn clipboard
    }
  }

  function addDraftRow() {
    if (drafts.length >= MAX_CANDIDATES) return;
    const nextId = drafts.reduce((max, d) => Math.max(max, d.id), 0) + 1;
    setDrafts((prev) => [...prev, { id: nextId, url: "", priceText: "", shipText: "" }]);
  }

  function removeDraftRow(id: number) {
    setDrafts((prev) => {
      const next = prev.filter((d) => d.id !== id);
      return next.length > 0 ? next : [{ ...INITIAL_DRAFT }];
    });
  }

  function clearAllDrafts() {
    setDrafts([{ ...INITIAL_DRAFT }]);
    setError(null);
    setData((prev) =>
      prev
        ? {
            ...prev,
            candidates: [],
            recommended_index: null,
          }
        : null,
    );
  }

  function updateDraft(id: number, patch: Partial<CandidateDraft>) {
    setDrafts((prev) => prev.map((d) => (d.id === id ? { ...d, ...patch } : d)));
  }

  async function handleCompare(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const filled = drafts.filter((d) => d.url.trim().length > 0);
    if (filled.length === 0) {
      setError("Bạn dán ít nhất một link sản phẩm Shopee hoặc TikTok Shop nhé.");
      return;
    }

    const candidates: MarketplaceCandidateInput[] = filled.map((d) => ({
      url: d.url.trim(),
      price_vnd: parseVndInput(d.priceText),
      shipping_fee_vnd: parseVndInput(d.shipText),
    }));

    setLoading(true);
    setError(null);
    try {
      const res = await prepareMarketplaces({
        category: intent.category,
        color: intent.color,
        budget_max_vnd: intent.budget_max_vnd,
        candidates,
      });
      setData(res);
    } catch (err) {
      const msg =
        err instanceof ApiError
          ? err.message
          : "Link hoặc số tiền chưa hợp lệ. Bạn kiểm tra lại nhé.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }

  const shopeeDest = data?.destinations.find((d) => d.marketplace === "shopee");
  const tiktokDest = data?.destinations.find((d) => d.marketplace === "tiktok_shop");
  const hasAnyInputOrResults =
    drafts.length > 1 ||
    drafts.some(
      (d) =>
        d.url.trim().length > 0 || d.priceText.trim().length > 0 || d.shipText.trim().length > 0,
    ) ||
    (data !== null && data.candidates.length > 0);

  return (
    <section
      aria-label="Tìm và so sánh trên Shopee hoặc TikTok Shop"
      className="rounded-2xl border border-slate-200/90 bg-white shadow-sm"
    >
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        className="flex min-h-[52px] w-full items-center justify-between gap-3 px-4 py-3 text-left"
      >
        <div className="min-w-0 flex-1">
          <span className="block text-sm font-bold text-slate-900">
            Tìm &amp; so sánh trên Shopee / TikTok Shop
          </span>
          <span className="block text-xs text-slate-500">
            Mở sàn tìm nhanh, dán tối đa 5 link và so tổng tiền theo giá bạn nhập
          </span>
        </div>
        <svg
          aria-hidden="true"
          viewBox="0 0 20 20"
          fill="currentColor"
          className={`h-5 w-5 shrink-0 text-slate-500 transition ${open ? "rotate-180" : ""}`}
        >
          <path
            fillRule="evenodd"
            d="M5.23 7.21a.75.75 0 0 1 1.06.02L10 11.168l3.71-3.938a.75.75 0 1 1 1.08 1.04l-4.25 4.5a.75.75 0 0 1-1.08 0l-4.25-4.5a.75.75 0 0 1 .02-1.06Z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {open ? (
        <div className="space-y-4 border-t border-slate-100 p-4">
          {/* Lối vào nhanh Shopee & TikTok Shop */}
          {data ? (
            <div className="space-y-2.5">
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {shopeeDest && isSafeHttpsUrl(shopeeDest.url) ? (
                  <a
                    href={shopeeDest.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl bg-teal-700 px-3.5 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800"
                  >
                    <span>Tìm trên Shopee</span>
                    <span aria-hidden="true">↗</span>
                  </a>
                ) : null}

                {tiktokDest && isSafeHttpsUrl(tiktokDest.url) ? (
                  <a
                    href={tiktokDest.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm font-bold text-slate-800 transition hover:bg-slate-50"
                  >
                    <span>Mở TikTok Shop</span>
                    <span aria-hidden="true">↗</span>
                  </a>
                ) : null}
              </div>

              {data.search_term ? (
                <div className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-1.5 text-xs text-slate-700">
                  <span className="truncate">
                    Từ khoá tìm trên TikTok Shop:{" "}
                    <strong className="text-slate-900">{data.search_term}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => void handleCopySearchTerm(data.search_term)}
                    className="inline-flex min-h-[44px] shrink-0 items-center rounded-lg border border-teal-200 bg-white px-3 font-semibold text-teal-800 hover:bg-teal-50"
                  >
                    {copied ? "Đã sao chép" : "Sao chép"}
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}

          {/* Form dán link & nhập giá/ship */}
          <form onSubmit={(e) => void handleCompare(e)} className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
                So sánh link bạn chọn (tối đa 5)
              </h3>
              <div className="flex items-center gap-1.5">
                {hasAnyInputOrResults ? (
                  <button
                    type="button"
                    onClick={clearAllDrafts}
                    className="inline-flex min-h-[44px] items-center rounded-xl border border-slate-200 bg-white px-3 text-xs font-bold text-slate-600 hover:bg-slate-100"
                  >
                    Xoá danh sách
                  </button>
                ) : null}
                {drafts.length < MAX_CANDIDATES ? (
                  <button
                    type="button"
                    onClick={addDraftRow}
                    className="inline-flex min-h-[44px] items-center rounded-xl border border-teal-200 bg-teal-50/70 px-3 text-xs font-bold text-teal-800 hover:bg-teal-100"
                  >
                    + Thêm link
                  </button>
                ) : null}
              </div>
            </div>

            {/* Gợi ý định dạng link hợp lệ */}
            <div className="rounded-xl border border-slate-200 bg-slate-50/90 px-3 py-2 text-xs leading-relaxed text-slate-600">
              <p className="font-semibold text-slate-700">Định dạng link hợp lệ (bắt đầu bằng https://):</p>
              <p className="mt-0.5">
                • Shopee: <span className="font-mono text-[11px] text-slate-800">shopee.vn</span>,{" "}
                <span className="font-mono text-[11px] text-slate-800">s.shopee.vn</span>,{" "}
                <span className="font-mono text-[11px] text-slate-800">vn.shp.ee</span>
              </p>
              <p>
                • TikTok Shop:{" "}
                <span className="font-mono text-[11px] text-slate-800">shop.tiktok.com</span>,{" "}
                <span className="font-mono text-[11px] text-slate-800">vt.tiktok.com</span>,{" "}
                <span className="font-mono text-[11px] text-slate-800">vm.tiktok.com</span>
              </p>
            </div>

            <div className="space-y-2.5">
              {drafts.map((row, idx) => (
                <div
                  key={row.id}
                  className="space-y-2 rounded-xl border border-slate-200 bg-slate-50/70 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-700">Mẫu #{idx + 1}</span>
                    {drafts.length > 1 ? (
                      <button
                        type="button"
                        onClick={() => removeDraftRow(row.id)}
                        className="inline-flex min-h-[44px] items-center rounded-lg px-2.5 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                      >
                        Xoá dòng
                      </button>
                    ) : null}
                  </div>

                  <input
                    type="url"
                    value={row.url}
                    onChange={(e) => updateDraft(row.id, { url: e.target.value })}
                    placeholder="https://shopee.vn/... hoặc https://vt.tiktok.com/..."
                    aria-label={`Link sản phẩm mẫu ${idx + 1}`}
                    className="min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none"
                  />

                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="number"
                      inputMode="numeric"
                      min={0}
                      step={1000}
                      value={row.priceText}
                      onChange={(e) => updateDraft(row.id, { priceText: e.target.value })}
                      placeholder="Giá bạn nhập (VND)"
                      aria-label={`Giá bạn nhập mẫu ${idx + 1}`}
                      className="min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none"
                    />
                    <input
                      type="number"
                      inputMode="numeric"
                      min={0}
                      step={1000}
                      value={row.shipText}
                      onChange={(e) => updateDraft(row.id, { shipText: e.target.value })}
                      placeholder="Ship bạn nhập (VND)"
                      aria-label={`Phí ship bạn nhập mẫu ${idx + 1}`}
                      className="min-h-[44px] w-full rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none"
                    />
                  </div>
                </div>
              ))}
            </div>

            {error ? (
              <p role="alert" className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-950">
                {error}
              </p>
            ) : null}

            <button
              type="submit"
              disabled={loading}
              className="inline-flex min-h-[44px] w-full items-center justify-center rounded-xl bg-teal-700 px-4 text-sm font-bold text-white shadow-sm transition hover:bg-teal-800 disabled:opacity-60"
            >
              {loading ? "Đang kiểm tra…" : "So sánh ngân sách"}
            </button>
          </form>

          {/* Kết quả so sánh từ backend */}
          {data && data.candidates.length > 0 ? (
            <div className="space-y-2.5 pt-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
                  Kết quả so sánh
                </h3>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                  Theo giá và phí ship bạn nhập
                </span>
              </div>

              {data.candidates.map((cand, idx) => {
                const isRecommended = data.recommended_index === idx;
                const mpName = marketplaceLabel(cand.marketplace);
                const linkKindLabel =
                  cand.link_kind === "shared_link" ? "Link chia sẻ" : "Trang sản phẩm";
                const statusBadge =
                  cand.budget_status === "pass"
                    ? {
                        cls: "bg-emerald-50 text-emerald-800 ring-emerald-200",
                        text: "✓ Trong ngân sách",
                      }
                    : cand.budget_status === "fail"
                      ? {
                          cls: "bg-rose-50 text-rose-800 ring-rose-200",
                          text: "✗ Vượt ngân sách",
                        }
                      : {
                          cls: "bg-amber-50 text-amber-900 ring-amber-300",
                          text: "? Chưa đủ giá/ship",
                        };

                return (
                  <div
                    key={`${cand.open_url}-${idx}`}
                    className={`rounded-xl border p-3.5 ${
                      isRecommended
                        ? "border-teal-400 bg-teal-50/50 ring-1 ring-teal-300"
                        : "border-slate-200 bg-white"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-sm font-bold text-slate-900">
                          Mẫu #{idx + 1} · {mpName}
                        </span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                          {linkKindLabel}
                        </span>
                        {isRecommended ? (
                          <span className="rounded-full bg-teal-700 px-2.5 py-0.5 text-xs font-bold text-white">
                            ★ Gợi ý tốt nhất
                          </span>
                        ) : null}
                      </div>

                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-bold ring-1 ring-inset ${statusBadge.cls}`}
                      >
                        {statusBadge.text}
                      </span>
                    </div>

                    <div className="mt-2 flex items-baseline justify-between gap-2">
                      <span className="text-xs text-slate-600">
                        Theo giá và phí ship bạn nhập
                        {cand.price_vnd !== null ? ` (${formatVnd(cand.price_vnd)}` : ""}
                        {cand.price_vnd !== null && cand.shipping_fee_vnd !== null
                          ? ` + ship ${formatVnd(cand.shipping_fee_vnd)})`
                          : cand.price_vnd !== null
                            ? ")"
                            : ""}
                      </span>
                      <span className="text-base font-extrabold text-teal-700">
                        {cand.total_vnd !== null ? formatVnd(cand.total_vnd) : "Chưa tính được"}
                      </span>
                    </div>

                    {isSafeHttpsUrl(cand.open_url) ? (
                      <a
                        href={cand.open_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-3 inline-flex min-h-[44px] w-full items-center justify-center gap-1.5 rounded-xl bg-teal-700 px-3.5 text-sm font-bold text-white shadow-sm hover:bg-teal-800"
                      >
                        <span>Mở trên {mpName}</span>
                        <span aria-hidden="true">↗</span>
                      </a>
                    ) : null}
                  </div>
                );
              })}

              <p className="text-xs text-slate-500">
                Bạn tự kiểm tra tồn kho, size và chốt đơn trực tiếp trên sàn sau khi mở link.
              </p>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
