// Kiểu dữ liệu khớp 1:1 với docs/api-contract.md v1.2 và backend/saleai/schemas/{shop,marketplaces}.py.
// Mọi lời gọi API đi qua file này. NEXT_PUBLIC_USE_MOCKS=1 → trả dữ liệu trong mocks/ (ca demo chủ đạo).
import intentNewMock from "@/mocks/intent_new.json";
import intentDeltaMock from "@/mocks/intent_delta.json";
import searchWhiteMock from "@/mocks/search_white.json";
import searchLightBlueMock from "@/mocks/search_lightblue.json";
import recheckOkMock from "@/mocks/recheck_unchanged.json";
import recheckChangedMock from "@/mocks/recheck_changed.json";
import orderPrepareMock from "@/mocks/order_prepare.json";
import orderPrepareChangedMock from "@/mocks/order_prepare_changed.json";
import profileMock from "@/mocks/profile.json";

export { getAnonId, peekAnonId, clearAnonId, resetAnonId } from "./anon";
export { formatVnd, formatIsoDateVi } from "./format";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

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

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch {
    throw new ApiError("Không kết nối được máy chủ. Bạn kiểm tra mạng rồi thử lại nhé.", 0);
  }
  if (!res.ok) {
    let detail = "Chưa xử lý được yêu cầu, bạn thử lại nhé.";
    try {
      const body: unknown = await res.json();
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // giữ câu mặc định
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

// JSON mock suy kiểu rộng (string thay vì union) nên ép qua unknown; nội dung đã được validate bằng schema backend.
const fromMock = <T,>(data: unknown): T => data as T;

export async function transcribe(audio: Blob): Promise<TranscribeResponse> {
  if (USE_MOCKS) {
    await delay(600);
    return { transcript: "Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.", duration_ms: 3400 };
  }
  const form = new FormData();
  form.append("audio", audio, "voice.webm");
  return request<TranscribeResponse>("/shop/transcribe", { method: "POST", body: form });
}

export async function parseIntent(
  text: string,
  current: ShoppingIntent | null,
  anonId: string | null,
): Promise<IntentResponse> {
  if (USE_MOCKS) {
    await delay(500);
    return fromMock<IntentResponse>(current ? intentDeltaMock : intentNewMock);
  }
  return request<IntentResponse>("/shop/intent", json({ text, current, anon_id: anonId }));
}

export async function search(
  intent: ShoppingIntent,
  anonId: string | null,
  tempProfile: Profile | null = null,
): Promise<SearchResponse> {
  if (USE_MOCKS) {
    await delay(700);
    return fromMock<SearchResponse>(intent.color === "xanh_nhat" ? searchLightBlueMock : searchWhiteMock);
  }
  return request<SearchResponse>("/shop/search", json({ intent, anon_id: anonId, temp_profile: tempProfile }));
}

export async function recheck(
  offerId: string,
  intent: ShoppingIntent,
  anonId: string | null,
  size: string | null,
  tempProfile: Profile | null = null,
): Promise<RecheckResponse> {
  if (USE_MOCKS) {
    await delay(900);
    const changed = typeof window !== "undefined" && window.location.search.includes("drift=1");
    return fromMock<RecheckResponse>(changed ? recheckChangedMock : recheckOkMock);
  }
  return request<RecheckResponse>(
    `/shop/offers/${encodeURIComponent(offerId)}/recheck`,
    json({ intent, anon_id: anonId, temp_profile: tempProfile, size }),
  );
}

export async function prepareOrder(
  offerId: string,
  intent: ShoppingIntent,
  anonId: string | null,
  size: string | null,
  tempProfile: Profile | null = null,
): Promise<OrderPrepareResponse> {
  if (USE_MOCKS) {
    await delay(700);
    const changed = typeof window !== "undefined" && window.location.search.includes("drift=1");
    return fromMock<OrderPrepareResponse>(changed ? orderPrepareChangedMock : orderPrepareMock);
  }
  return request<OrderPrepareResponse>(
    "/shop/order/prepare",
    json({ intent, anon_id: anonId, temp_profile: tempProfile, offer_id: offerId, size }),
  );
}

export async function getProfile(anonId: string): Promise<Profile | null> {
  if (USE_MOCKS) return { ...fromMock<Profile>(profileMock), anon_id: anonId };
  try {
    return await request<Profile>(`/shop/profile?anon_id=${encodeURIComponent(anonId)}`);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export async function saveProfile(profile: Profile): Promise<Profile> {
  if (USE_MOCKS) return profile;
  return request<Profile>("/shop/profile", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
}

export async function deleteProfile(anonId: string): Promise<void> {
  if (USE_MOCKS) return;
  await request<{ deleted: boolean }>(`/shop/profile?anon_id=${encodeURIComponent(anonId)}`, { method: "DELETE" });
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
