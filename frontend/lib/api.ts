// Kiểu dữ liệu khớp 1:1 với docs/api-contract.md v1.2 và backend/saleai/schemas/{shop,marketplaces}.py.
// Mọi lời gọi API đi qua file này. NEXT_PUBLIC_USE_MOCKS=1 → tải động dữ liệu trong mocks/ (ca demo chủ đạo).

import { getSession, getSessionSnapshot, invalidateSession, sessionAbort } from "./session";
import { recordMockPrepare, recordMockSearch } from "./accountMock";
export { getAnonId, peekAnonId, clearAnonId, resetAnonId } from "./anon";
export { formatVnd, formatIsoDateVi } from "./format";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export const IS_MOCK_MODE = USE_MOCKS;

export type HealthResponse = {
  status: string;
  ai_mode: string;
};

export type Category = "ao_so_mi" | "ao_thun" | "quan_tay" | "quan_jean" | "vay" | "tui_xach" | "khac";
export type Color = "trang" | "den" | "xanh_nhat" | "xanh_navy" | "xam" | "be" | "hong" | "khac";
export type Fit = "om" | "regular" | "rong";
export type ProfileMode = "self" | "temp";
export type IntentField =
  | "category"
  | "occasion"
  | "keywords"
  | "color"
  | "budget_max_vnd"
  | "deadline"
  | "fit"
  | "material_avoid"
  | "profile_mode"
  | "save_profile";

export type DeadlineSpec = {
  kind: "weekday" | "date" | "days";
  weekday: number | null;
  inclusive: boolean;
  date: string | null;
  days: number | null;
};

export type ShoppingIntent = {
  category: Category | null;
  occasion: string | null;
  keywords: string[];
  color: Color | null;
  budget_max_vnd: number | null;
  deadline: DeadlineSpec | null;
  deliver_by: string | null;
  fit: Fit | null;
  material_avoid: string[];
  profile_mode: ProfileMode;
  save_profile: boolean;
  inferred_fields: IntentField[];
};

export type Measurements = {
  chest_cm: number | null;
  waist_cm: number | null;
  shoulder_cm: number | null;
  height_cm: number | null;
  weight_kg: number | null;
};

export type Profile = {
  anon_id: string;
  measurements: Measurements;
  fit_pref: Fit | null;
  region: string | null;
  default_budget_vnd: number | null;
  updated_at: string | null;
};

export type SizeRow = {
  size: string;
  chest_cm: number | null;
  shoulder_cm: number | null;
  length_cm: number | null;
  waist_cm: number | null;
};

export type SizeChart = { measure_type: "garment" | "body"; rows: SizeRow[] };

export type Offer = {
  offer_id: string;
  product_id: string;
  shop_id: string;
  shop_name: string;
  title: string;
  url: string;
  image_url: string | null;
  color: Color | null;
  color_label: string;
  category: Category;
  material: string | null;
  price_vnd: number;
  shipping_fee_vnd: number | null;
  verified_discount_vnd: number;
  momo_voucher_vnd: number;
  eta_from: string | null;
  eta_to: string | null;
  stock_by_size: Record<string, number> | null;
  variant_size: string | null;
  in_stock: boolean | null;
  size_chart: SizeChart | null;
  rating: number | null;
  review_count: number;
  return_days: number | null;
  source: "mock_catalog" | "woocommerce";
  checked_at: string;
};

export type CheckName = "budget" | "size" | "stock" | "delivery" | "color" | "category" | "trust";
export type CheckStatus = "pass" | "fail" | "unverified";
export type CheckReason =
  | "ok"
  | "over_budget"
  | "no_budget"
  | "no_size_chart"
  | "no_measurements"
  | "size_not_found"
  | "out_of_stock"
  | "stock_unknown"
  | "late"
  | "may_be_late"
  | "eta_unknown"
  | "no_deadline"
  | "color_mismatch"
  | "color_unknown"
  | "category_mismatch"
  | "price_anomaly"
  | "low_reviews"
  | "url_mismatch";

export type CheckResult = {
  name: CheckName;
  status: CheckStatus;
  reason: CheckReason;
  message: string;
  numbers: Record<string, number | string | null>;
};

export type RankedOffer = {
  offer: Offer;
  total_vnd: number | null;
  recommended_size: string | null;
  checks: CheckResult[];
  all_pass: boolean;
  score: number;
  reasons: string[];
  summary: string;
};

export type RelaxSuggestion = {
  field: "budget_max_vnd" | "deliver_by";
  new_value: number | string;
  label: string;
  extra_results: number;
};

export type TranscribeResponse = { transcript: string; duration_ms: number };

export type TranscribeStreamMessage =
  | { type: "partial"; text: string }
  | { type: "final"; text: string; duration_ms: number }
  | { type: "error"; detail: string };

export type IntentResponse = {
  intent: ShoppingIntent;
  mode: "new" | "delta";
  changed_fields: string[];
  needs_clarification: string[];
};

export type SearchResponse = {
  intent: ShoppingIntent;
  results: RankedOffer[];
  rejected: RankedOffer[];
  relax_suggestions: RelaxSuggestion[];
  profile_used: "self" | "temp" | "none";
  checked_at: string;
  unavailable_shops: string[];
};

export type FieldChange = { field: string; before: number | string | null; after: number | string | null };

export type RecheckResponse = {
  status: "unchanged" | "changed" | "no_longer_fits" | "unavailable";
  changes: FieldChange[];
  result: RankedOffer | null;
  open_url: string;
  checked_at: string;
};

export type OrderSummary = {
  offer_id: string;
  title: string;
  shop_name: string;
  color_label: string;
  size: string | null;
  price_vnd: number;
  shipping_fee_vnd: number | null;
  verified_discount_vnd: number;
  momo_voucher_vnd: number;
  total_vnd: number | null;
  eta_from: string | null;
  eta_to: string | null;
  return_days: number | null;
  open_url: string;
};

export type OrderPrepareResponse = {
  simulated: boolean;
  recheck_status: RecheckResponse["status"];
  order: OrderSummary;
  checks: CheckResult[];
  can_pay: boolean;
  note: string;
};

export type Marketplace = "shopee" | "tiktok_shop";
export type LinkKind = "product_page" | "shared_link";
export type BudgetStatus = "pass" | "fail" | "unverified";

export type MarketplaceCandidateInput = {
  url: string;
  price_vnd?: number | null;
  shipping_fee_vnd?: number | null;
};

export type MarketplacePrepareRequest = {
  category: Category | null;
  color: Color | null;
  budget_max_vnd: number | null;
  candidates: MarketplaceCandidateInput[];
};

export type MarketplaceDestination = {
  marketplace: Marketplace;
  url: string;
};

export type MarketplaceCandidate = {
  marketplace: Marketplace;
  open_url: string;
  link_kind: LinkKind;
  price_vnd: number | null;
  shipping_fee_vnd: number | null;
  total_vnd: number | null;
  budget_status: BudgetStatus;
};

export type MarketplacePrepareResponse = {
  search_term: string;
  destinations: MarketplaceDestination[];
  candidates: MarketplaceCandidate[];
  recommended_index: number | null;
};

export type OutfitTopCategory = "ao_so_mi" | "ao_thun";
export type OutfitBottomCategory = "quan_tay" | "quan_jean";

export type OutfitRequest = {
  top_category: OutfitTopCategory;
  top_size: string;
  bottom_category: OutfitBottomCategory;
  bottom_size: string;
  budget_max_vnd: number;
};

export type OutfitItem = {
  offer_id: string;
  title: string;
  color_label: string;
  shop_name: string;
  size: string;
  price_vnd: number;
  shipping_fee_vnd: number;
  verified_discount_vnd: number;
  subtotal_vnd: number;
  trust_warning: string | null;
};

export type OutfitPlan = {
  budget_status: BudgetStatus;
  budget_max_vnd: number;
  total_vnd: number | null;
  remaining_vnd: number | null;
  over_budget_vnd: number | null;
  items: OutfitItem[];
  message: string;
};

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function createAbortError(): Error {
  if (typeof DOMException !== "undefined") {
    return new DOMException("The operation was aborted.", "AbortError");
  }
  const err = new Error("The operation was aborted.");
  err.name = "AbortError";
  return err;
}

export function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

function parseRetryAfter(headerValue: string | null): number | undefined {
  if (!headerValue) return undefined;
  const trimmed = headerValue.trim();
  if (/^\d+$/.test(trimmed)) {
    const sec = Number.parseInt(trimmed, 10);
    return Number.isFinite(sec) && sec > 0 ? sec : undefined;
  }
  const parsedDate = Date.parse(trimmed);
  if (!Number.isNaN(parsedDate)) {
    const diffSec = Math.ceil((parsedDate - Date.now()) / 1000);
    return diffSec > 0 ? diffSec : undefined;
  }
  return undefined;
}

function defaultErrorMessage(status: number, retryAfterSeconds?: number): string {
  if (status === 429) {
    return retryAfterSeconds
      ? `Bạn gửi hơi nhanh, vui lòng chờ khoảng ${retryAfterSeconds} giây rồi thử lại nhé.`
      : "Bạn gửi hơi nhanh, vui lòng chờ vài giây rồi thử lại nhé.";
  }
  if (status === 503) {
    return "Máy chủ hoặc shop đang tạm bận, bạn thử lại sau giây lát nhé.";
  }
  return "Chưa xử lý được yêu cầu, bạn thử lại nhé.";
}

function normalizeAnonId(anonId: string | null | undefined): string | null {
  if (!anonId) return null;
  const trimmed = anonId.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  const effectiveSignal = signal ?? init?.signal;
  const mutation = !["GET", "HEAD"].includes(init?.method?.toUpperCase() ?? "GET");
  const startedSession = getSessionSnapshot();
  const session = mutation ? await getSession() : getSessionSnapshot();
  if (startedSession.status === "ready" && startedSession.epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (effectiveSignal?.aborted) throw sessionAbort();
  const epoch = getSessionSnapshot().epoch;
  const headers = new Headers(init?.headers);
  if (mutation && session.user && session.csrf_token) headers.set("X-CSRF-Token", session.csrf_token);
  const fetchInit: RequestInit | undefined =
    { ...init, headers, signal: effectiveSignal, credentials: "include", ...(path.startsWith("/account/") || path === "/account" ? { cache: "no-store" as const } : {}) };
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, fetchInit);
  } catch (err) {
    if (isAbortError(err) || effectiveSignal?.aborted) {
      throw err;
    }
    throw new ApiError("Không kết nối được máy chủ. Bạn kiểm tra mạng rồi thử lại nhé.", 0);
  }
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (!res.ok) {
    if (res.status === 401) invalidateSession();
    const retryAfterSeconds =
      res.status === 429 ? parseRetryAfter(res.headers.get("Retry-After")) : undefined;
    let detail = defaultErrorMessage(res.status, retryAfterSeconds);
    try {
      const body: unknown = await res.json();
      if (
        body &&
        typeof body === "object" &&
        "detail" in body &&
        typeof body.detail === "string" &&
        body.detail.trim().length > 0
      ) {
        detail = body.detail;
      }
    } catch (err) {
      if (isAbortError(err) || effectiveSignal?.aborted) {
        throw err;
      }
      // giữ câu mặc định theo mã lỗi
    }
    throw new ApiError(detail, res.status, retryAfterSeconds);
  }
  const result = await res.json() as T;
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  return result;
}

const json = (body: unknown, signal?: AbortSignal): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
  signal,
});

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  if (signal?.aborted) {
    return Promise.reject(createAbortError());
  }
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(createAbortError());
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

// JSON mock suy kiểu rộng (string thay vì union) nên ép qua unknown; nội dung đã được validate bằng schema backend.
const fromMock = <T,>(data: unknown): T => data as T;

function hasQueryFlag(key: string, expected = "1"): boolean {
  if (typeof window === "undefined") return false;
  return new URLSearchParams(window.location.search).get(key) === expected;
}

function buildMockTrustPreviewOffer(isLightBlue: boolean): RankedOffer {
  const color: Color = isLightBlue ? "xanh_nhat" : "trang";
  const colorLabel = isLightBlue ? "Xanh nhạt" : "Trắng";
  return {
    offer: {
      offer_id: `soi-may-giasoc-${color}`,
      product_id: "soi-may-giasoc",
      shop_id: "soi-may",
      shop_name: "Sợi Mây (HƯ CẤU)",
      title: "Sơ mi công sở giá sốc",
      url: "https://example.com/saleai-demo/soi-may-giasoc",
      image_url: null,
      color,
      color_label: colorLabel,
      category: "ao_so_mi",
      material: "Cotton pha",
      price_vnd: 129000,
      shipping_fee_vnd: 30000,
      verified_discount_vnd: 0,
      momo_voucher_vnd: 0,
      eta_from: "2026-12-05",
      eta_to: "2026-12-06",
      stock_by_size: { M: 5, L: 8, XL: 4 },
      variant_size: null,
      in_stock: null,
      size_chart: {
        measure_type: "garment",
        rows: [
          { size: "M", chest_cm: 96, shoulder_cm: 42, length_cm: 70, waist_cm: null },
          { size: "L", chest_cm: 102, shoulder_cm: 44, length_cm: 72, waist_cm: null },
          { size: "XL", chest_cm: 108, shoulder_cm: 46, length_cm: 74, waist_cm: null },
        ],
      },
      rating: 5.0,
      review_count: 3,
      return_days: 7,
      source: "mock_catalog",
      checked_at: "2026-12-04T20:46:10+07:00",
    },
    total_vnd: 159000,
    recommended_size: "L",
    checks: [
      {
        name: "budget",
        status: "pass",
        reason: "ok",
        message: "129.000đ + ship 30.000đ = 159.000đ, trong ngân sách 500.000đ",
        numbers: { total_vnd: 159000, budget_max_vnd: 500000 },
      },
      {
        name: "size",
        status: "pass",
        reason: "ok",
        message: "Size L theo bảng size của shop (số đo áo: ngực 102cm, bạn cần ≥ 100cm)",
        numbers: { size: "L", need_chest_cm: 100, row_chest_cm: 102 },
      },
      {
        name: "stock",
        status: "pass",
        reason: "ok",
        message: `Còn 8 áo size L màu ${colorLabel.toLowerCase()}`,
        numbers: { size: "L", stock: 8 },
      },
      {
        name: "delivery",
        status: "pass",
        reason: "ok",
        message: "Dự kiến giao Thứ Bảy–Chủ nhật, kịp trước Thứ Hai",
        numbers: {
          eta_from: "2026-12-05",
          eta_to: "2026-12-06",
          deliver_by: "2026-12-06",
        },
      },
      {
        name: "color",
        status: "pass",
        reason: "ok",
        message: `Màu ${colorLabel.toLowerCase()}`,
        numbers: {},
      },
      {
        name: "trust",
        status: "unverified",
        reason: "price_anomaly",
        message:
          "Cần cẩn thận: Giá 129.000đ thấp hơn một nửa mức thường thấy (420.000đ) của cùng loại; Mới có 3 đánh giá, chưa đủ để tin.",
        numbers: {
          price_vnd: 129000,
          median_price_vnd: 420000,
          review_count: 3,
        },
      },
    ],
    all_pass: false,
    score: 0.62,
    reasons: ["Giá thấp bất thường so với cùng loại", "Mới có 3 đánh giá"],
    summary:
      "Mẫu này 159.000đ cả ship, nhưng giá thấp bất thường và rất ít đánh giá — bạn nên kiểm tra kỹ shop trước khi mua.",
  };
}

export async function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  if (USE_MOCKS) {
    return { status: "ok", ai_mode: "mock" };
  }
  return request<HealthResponse>("/health", { method: "GET" }, signal);
}

export function getTranscribeStreamUrl(): string | null {
  const trimmed = BASE.trim();
  if (!trimmed) return null;
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return null;
  }
  if (parsed.protocol === "https:") {
    parsed.protocol = "wss:";
  } else if (parsed.protocol === "http:") {
    parsed.protocol = "ws:";
  } else {
    return null;
  }
  const cleanPath = parsed.pathname.replace(/\/+$/, "");
  parsed.pathname = `${cleanPath}/shop/transcribe/stream`;
  parsed.search = "";
  parsed.hash = "";
  return parsed.toString();
}

export async function transcribe(audio: Blob, signal?: AbortSignal): Promise<TranscribeResponse> {
  if (USE_MOCKS) {
    await delay(600, signal);
    return { transcript: "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.", duration_ms: 3400 };
  }
  const mime = audio.type.split(";")[0].trim().toLowerCase();
  const ext =
    mime === "audio/ogg"
      ? "ogg"
      : mime === "audio/wav" || mime === "audio/x-wav"
        ? "wav"
        : mime === "audio/mp4" || mime === "audio/m4a" || mime === "audio/x-m4a"
          ? "m4a"
          : "webm";
  const form = new FormData();
  form.append("audio", audio, `voice.${ext}`);
  return request<TranscribeResponse>("/shop/transcribe", { method: "POST", body: form }, signal);
}

export async function parseIntent(
  text: string,
  current: ShoppingIntent | null,
  anonId: string | null,
  signal?: AbortSignal,
): Promise<IntentResponse> {
  if (USE_MOCKS) {
    await delay(500, signal);
    const mod = current
      ? await import("@/mocks/intent_delta.json")
      : await import("@/mocks/intent_new.json");
    return fromMock<IntentResponse>(mod.default);
  }
  return request<IntentResponse>(
    "/shop/intent",
    json({ text, current, anon_id: normalizeAnonId(anonId) }, signal),
  );
}

export async function search(
  intent: ShoppingIntent,
  anonId: string | null,
  tempProfile: Profile | null = null,
  signal?: AbortSignal,
  idempotencyKey: string = crypto.randomUUID(),
): Promise<SearchResponse> {
  if (USE_MOCKS) {
    const epoch = getSessionSnapshot().epoch;
    await delay(700, signal);
    if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
    const isLightBlue = intent.color === "xanh_nhat";
    const mod = isLightBlue
      ? await import("@/mocks/search_lightblue.json")
      : await import("@/mocks/search_white.json");
    const res = fromMock<SearchResponse>(mod.default);
    const trustPreview = hasQueryFlag("trust", "1");
    const results = trustPreview
      ? [...res.results, buildMockTrustPreviewOffer(isLightBlue)]
      : res.results;
    recordMockSearch(intent, idempotencyKey);
    return { ...res, intent, results, unavailable_shops: res.unavailable_shops ?? [] };
  }
  const res = await request<SearchResponse>(
    "/shop/search",
    { ...json({ intent, anon_id: normalizeAnonId(anonId), temp_profile: tempProfile }, signal), headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey } },
  );
  return { ...res, unavailable_shops: res.unavailable_shops ?? [] };
}

export async function recheck(
  offerId: string,
  intent: ShoppingIntent,
  anonId: string | null,
  size: string | null,
  tempProfile: Profile | null = null,
  signal?: AbortSignal,
): Promise<RecheckResponse> {
  if (USE_MOCKS) {
    await delay(900, signal);
    const changed = typeof window !== "undefined" && window.location.search.includes("drift=1");
    const mod = changed
      ? await import("@/mocks/recheck_changed.json")
      : await import("@/mocks/recheck_unchanged.json");
    return fromMock<RecheckResponse>(mod.default);
  }
  return request<RecheckResponse>(
    `/shop/offers/${encodeURIComponent(offerId)}/recheck`,
    json({ intent, anon_id: normalizeAnonId(anonId), temp_profile: tempProfile, size }, signal),
  );
}

export async function prepareOrder(
  offerId: string,
  intent: ShoppingIntent,
  anonId: string | null,
  size: string | null,
  tempProfile: Profile | null = null,
  signal?: AbortSignal,
  idempotencyKey: string = crypto.randomUUID(),
): Promise<OrderPrepareResponse> {
  if (USE_MOCKS) {
    const epoch = getSessionSnapshot().epoch;
    await delay(700, signal);
    if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
    const changed = typeof window !== "undefined" && window.location.search.includes("drift=1");
    const mod = changed
      ? await import("@/mocks/order_prepare_changed.json")
      : await import("@/mocks/order_prepare.json");
    recordMockPrepare(offerId, intent, size, idempotencyKey);
    return fromMock<OrderPrepareResponse>(mod.default);
  }
  return request<OrderPrepareResponse>(
    "/shop/order/prepare",
    { ...json({ intent, anon_id: normalizeAnonId(anonId), temp_profile: tempProfile, offer_id: offerId, size }, signal), headers: { "Content-Type": "application/json", "Idempotency-Key": idempotencyKey } },
  );
}

export async function getProfile(anonId: string, signal?: AbortSignal): Promise<Profile | null> {
  const epoch = getSessionSnapshot().epoch;
  const session = await getSession();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (session.user) {
    const { getAccountProfile } = await import("./account");
    if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
    return { ...await getAccountProfile(), anon_id: normalizeAnonId(anonId) ?? anonId };
  }
  const normalized = normalizeAnonId(anonId);
  if (!normalized) return null;
  if (USE_MOCKS) {
    const mod = await import("@/mocks/profile.json");
    return { ...fromMock<Profile>(mod.default), anon_id: normalized };
  }
  try {
    return await request<Profile>(`/shop/profile?anon_id=${encodeURIComponent(normalized)}`, undefined, signal);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export async function saveProfile(profile: Profile): Promise<Profile> {
  const epoch = getSessionSnapshot().epoch;
  const session = await getSession();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (session.user) {
    const { saveAccountProfile } = await import("./account");
    if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
    const { anon_id, ...accountProfile } = profile;
    return { ...await saveAccountProfile(accountProfile), anon_id };
  }
  if (USE_MOCKS) return profile;
  return request<Profile>("/shop/profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
}

export async function deleteProfile(anonId: string): Promise<void> {
  const epoch = getSessionSnapshot().epoch;
  const session = await getSession();
  if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
  if (session.user) {
    const { deleteAccountProfile } = await import("./account");
    if (epoch !== getSessionSnapshot().epoch) throw sessionAbort();
    return deleteAccountProfile();
  }
  const normalized = normalizeAnonId(anonId);
  if (!normalized || USE_MOCKS) return;
  await request<{ deleted: boolean }>(`/shop/profile?anon_id=${encodeURIComponent(normalized)}`, { method: "DELETE" });
}

const MOCK_CATEGORIES: Record<Category, string> = {
  ao_so_mi: "áo sơ mi",
  ao_thun: "áo thun",
  quan_tay: "quần tây",
  quan_jean: "quần jean",
  vay: "váy",
  tui_xach: "túi xách",
  khac: "",
};

const MOCK_COLORS: Record<Color, string> = {
  trang: "trắng",
  den: "đen",
  xanh_nhat: "xanh nhạt",
  xanh_navy: "xanh navy",
  xam: "xám",
  be: "be",
  hong: "hồng",
  khac: "",
};

export async function prepareMarketplaces(
  body: MarketplacePrepareRequest,
): Promise<MarketplacePrepareResponse> {
  if (USE_MOCKS) {
    await delay(300);
    const parts = [
      body.category ? MOCK_CATEGORIES[body.category] : "",
      body.color ? MOCK_COLORS[body.color] : "",
    ].filter(Boolean);
    const searchTerm = parts.join(" ");
    const shopeeUrl = searchTerm
      ? `https://shopee.vn/search?keyword=${encodeURIComponent(searchTerm)}`
      : "https://shopee.vn/";
    const candidates: MarketplaceCandidate[] = body.candidates.map((row) => {
      const trimmed = row.url.trim();
      const isShopee =
        trimmed.startsWith("https://shopee.vn/") ||
        trimmed.startsWith("https://www.shopee.vn/") ||
        trimmed.startsWith("https://s.shopee.vn/") ||
        trimmed.startsWith("https://vn.shp.ee/");
      const isTikTok =
        trimmed.startsWith("https://shop.tiktok.com/") ||
        trimmed.startsWith("https://tiktok.com/") ||
        trimmed.startsWith("https://www.tiktok.com/") ||
        trimmed.startsWith("https://vt.tiktok.com/") ||
        trimmed.startsWith("https://vm.tiktok.com/");
      if (!isShopee && !isTikTok) {
        throw new ApiError(
          "Chỉ nhận link sản phẩm hoặc link chia sẻ Shopee Việt Nam và TikTok Shop.",
          422,
        );
      }
      const marketplace: Marketplace = isShopee ? "shopee" : "tiktok_shop";
      const linkKind: LinkKind =
        trimmed.includes("s.shopee.vn") ||
        trimmed.includes("vn.shp.ee") ||
        trimmed.includes("vt.tiktok.com") ||
        trimmed.includes("vm.tiktok.com")
          ? "shared_link"
          : "product_page";
      const price = row.price_vnd ?? null;
      const ship = row.shipping_fee_vnd ?? null;
      const total = price !== null && ship !== null ? price + ship : null;
      const budgetStatus: BudgetStatus =
        total === null || body.budget_max_vnd === null
          ? "unverified"
          : total <= body.budget_max_vnd
            ? "pass"
            : "fail";
      return {
        marketplace,
        open_url: trimmed,
        link_kind: linkKind,
        price_vnd: price,
        shipping_fee_vnd: ship,
        total_vnd: total,
        budget_status: budgetStatus,
      };
    });

    let recommendedIndex: number | null = null;
    let bestTotal: number | null = null;
    candidates.forEach((c, idx) => {
      if (
        c.total_vnd !== null &&
        (body.budget_max_vnd === null || c.total_vnd <= body.budget_max_vnd) &&
        (bestTotal === null || c.total_vnd < bestTotal)
      ) {
        bestTotal = c.total_vnd;
        recommendedIndex = idx;
      }
    });

    return {
      search_term: searchTerm,
      destinations: [
        { marketplace: "shopee", url: shopeeUrl },
        { marketplace: "tiktok_shop", url: "https://shop.tiktok.com/vn" },
      ],
      candidates,
      recommended_index: recommendedIndex,
    };
  }
  return request<MarketplacePrepareResponse>("/shop/marketplaces/prepare", json(body));
}

export async function ocrSizeChart(
  image: File,
  measureType: "garment" | "body",
): Promise<SizeChart> {
  if (USE_MOCKS) {
    throw new ApiError("Chế độ thử không bật đọc ảnh bảng size (OCR).", 404);
  }
  const form = new FormData();
  form.append("image", image);
  form.append("measure_type", measureType);
  return request<SizeChart>("/shop/ocr/size-chart", { method: "POST", body: form });
}

type OutfitDemoFixtures = {
  pass_900: OutfitPlan;
  pass_1200: OutfitPlan;
  fail_700: OutfitPlan;
  pass_casual_900: OutfitPlan;
  pass_700_trust: OutfitPlan;
  unverified: OutfitPlan;
};

export async function planOutfit(
  body: OutfitRequest,
  signal?: AbortSignal,
): Promise<OutfitPlan> {
  if (USE_MOCKS) {
    await delay(450, signal);
    const mod = await import("@/mocks/outfit_demo.json");
    const fixtures = fromMock<OutfitDemoFixtures>(mod.default);

    let chosen: OutfitPlan;
    if (body.budget_max_vnd <= 0 || hasQueryFlag("outfit", "unverified")) {
      chosen = fixtures.unverified;
    } else if (hasQueryFlag("trust", "1")) {
      chosen = fixtures.pass_700_trust;
    } else if (body.top_category === "ao_thun") {
      chosen = body.budget_max_vnd <= 700000 ? fixtures.pass_700_trust : fixtures.pass_casual_900;
    } else if (body.budget_max_vnd < 781000) {
      chosen = fixtures.fail_700;
    } else if (body.budget_max_vnd >= 1200000) {
      chosen = fixtures.pass_1200;
    } else {
      chosen = fixtures.pass_900;
    }

    return {
      ...chosen,
      items: chosen.items.map((item, idx) => ({
        ...item,
        size: idx === 0 ? body.top_size : body.bottom_size,
      })),
    };
  }
  return request<OutfitPlan>("/demo-store/api/outfit", json(body, signal), signal);
}
