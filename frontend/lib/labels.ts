import type { Category, CheckReason, Color, DeadlineSpec, Fit } from "./api";

export const CATEGORY_LABELS: Record<Category, string> = {
  ao_so_mi: "Áo sơ mi",
  ao_thun: "Áo thun",
  quan_tay: "Quần tây",
  quan_jean: "Quần jean",
  vay: "Váy",
  tui_xach: "Túi xách",
  khac: "Khác",
};

export const COLOR_LABELS: Record<Color, string> = {
  trang: "Trắng",
  den: "Đen",
  xanh_nhat: "Xanh nhạt",
  xanh_navy: "Xanh navy",
  xam: "Xám",
  be: "Be",
  hong: "Hồng",
  khac: "Khác",
};

export const FIT_LABELS: Record<Fit, string> = {
  om: "Ôm gọn",
  regular: "Vừa vặn (Regular)",
  rong: "Thoải mái (Rộng)",
};

const WEEKDAY_SHORT: Record<number, string> = {
  0: "T2",
  1: "T3",
  2: "T4",
  3: "T5",
  4: "T6",
  5: "T7",
  6: "CN",
};

export function formatShortDateDdMm(isoDate: string): string {
  const parts = isoDate.split("-");
  if (parts.length !== 3) return isoDate;
  const [, mm, dd] = parts;
  if (!mm || !dd) return isoDate;
  return `${dd}/${mm}`;
}

export function formatTimeHm(isoDateTime: string): string {
  const match = isoDateTime.match(/T(\d{2}:\d{2})/);
  if (match && match[1]) {
    return match[1];
  }
  return isoDateTime;
}

export function formatDeadlineChip(deadline: DeadlineSpec | null, deliverBy: string | null): string | null {
  if (!deadline && !deliverBy) return null;
  const shortDate = deliverBy ? formatShortDateDdMm(deliverBy) : null;

  if (deadline?.kind === "weekday" && deadline.weekday !== null) {
    const dayLabel = WEEKDAY_SHORT[deadline.weekday] ?? `T${deadline.weekday + 2}`;
    const prefix = deadline.inclusive ? "Đến" : "Nhận trước";
    return shortDate ? `${prefix} ${dayLabel} (${shortDate})` : `${prefix} ${dayLabel}`;
  }
  if (deadline?.kind === "days" && deadline.days !== null) {
    return shortDate ? `Trong ${deadline.days} ngày (${shortDate})` : `Trong ${deadline.days} ngày`;
  }
  if (deadline?.kind === "date") {
    const dateTarget = shortDate ?? (deadline.date ? formatShortDateDdMm(deadline.date) : null);
    if (!dateTarget) return null;
    return deadline.inclusive ? `Đến ${dateTarget}` : `Nhận trước ${dateTarget}`;
  }
  if (shortDate) {
    return `Nhận trước ${shortDate}`;
  }
  return null;
}

export function formatEtaRange(etaFrom: string | null, etaTo: string | null): string {
  if (!etaFrom && !etaTo) return "Chưa rõ ngày giao";
  if (etaFrom && etaTo) {
    if (etaFrom === etaTo) return `Giao ${formatShortDateDdMm(etaFrom)}`;
    return `Giao ${formatShortDateDdMm(etaFrom)}–${formatShortDateDdMm(etaTo)}`;
  }
  const single = etaFrom ?? etaTo ?? "";
  return `Giao ${formatShortDateDdMm(single)}`;
}

export function getUnverifiedLabel(reason: CheckReason): string {
  switch (reason) {
    case "may_be_late":
      return "Có thể giao trễ";
    case "no_size_chart":
      return "Chưa xác nhận độ vừa";
    case "no_measurements":
      return "Chưa có số đo";
    case "color_unknown":
      return "Chưa rõ màu";
    case "price_anomaly":
    case "low_reviews":
    case "url_mismatch":
      return "Cần cẩn trọng";
    case "stock_unknown":
    case "eta_unknown":
    default:
      return "Chưa xác minh";
  }
}

export const CATALOG_SCOPE_MESSAGE =
  "SaleAI hiện hỗ trợ áo sơ mi, áo thun, quần tây, quần jean, váy và túi xách. Bạn thử một câu mẫu bên dưới nhé.";

export function getCatalogScopeMessage(isMock = false): string {
  if (isMock) {
    return "Chế độ thử hiện có áo sơ mi, áo thun, quần tây, quần jean, váy và túi xách. Bạn thử một câu mẫu bên dưới nhé.";
  }
  return CATALOG_SCOPE_MESSAGE;
}

export const CATEGORY_SAMPLE_PROMPTS: string[] = [
  "Tìm áo sơ mi trắng, dưới 500 nghìn cả ship.",
  "Tìm váy đen đi tiệc, dưới 600 nghìn.",
  "Tìm quần tây đen, dưới 400 nghìn.",
];

export function getClarificationQuestion(fields: string[], isMock = false): string {
  if (fields.includes("category")) {
    return getCatalogScopeMessage(isMock);
  }
  if (fields.includes("budget_max_vnd")) {
    return "Ngân sách tối đa cả ship của bạn khoảng bao nhiêu?";
  }
  if (fields.includes("color")) {
    return "Bạn ưu tiên màu nào cho món đồ này?";
  }
  return "Bạn nói rõ thêm một chút về món đồ muốn tìm giúp mình nhé.";
}
