"use strict";

const form = document.querySelector("#outfit");
const status = document.querySelector("#status");
const result = document.querySelector("#result");
const heading = document.querySelector("#result-heading");
const items = document.querySelector("#items");
const button = form.querySelector("button");
const money = new Intl.NumberFormat("vi-VN", {style: "currency", currency: "VND"});
let revision = 0;

function paragraph(value) {
  const node = document.createElement("p");
  node.textContent = value;
  return node;
}

function showItem(item) {
  const card = document.createElement("article");
  const title = document.createElement("h3");
  title.textContent = item.title;
  const link = document.createElement("a");
  link.href = "/demo-store/?" + new URLSearchParams({offer_id: item.offer_id});
  link.textContent = "Xem sản phẩm";
  card.append(title, paragraph(`${item.color_label} · Size ${item.size} · ${item.shop_name}`),
    paragraph(`Giá ${money.format(item.price_vnd)} · Giao hàng ${money.format(item.shipping_fee_vnd)}`));
  if (item.verified_discount_vnd) {
    card.append(paragraph(`Giảm giá ${money.format(item.verified_discount_vnd)}`));
  }
  card.append(paragraph(`Tổng món ${money.format(item.subtotal_vnd)}`));
  if (item.trust_warning) card.append(paragraph(item.trust_warning));
  card.append(link);
  return card;
}

async function getSizes() {
  const response = await fetch("/demo-store/api/catalog");
  if (!response.ok) throw new Error();
  const {products} = await response.json();
  for (const part of ["top", "bottom"]) {
    const category = form.elements.namedItem(`${part}_category`);
    const size = form.elements.namedItem(`${part}_size`);
    function fillSizes() {
      const previous = size.value;
      const options = new Set(products.filter(product => product.category === category.value)
        .flatMap(product => product.sizes));
      size.replaceChildren(...Array.from(options, value => new Option(value, value)));
      if (options.has(previous)) size.value = previous;
    }
    category.addEventListener("change", fillSizes);
    fillSizes();
  }
  button.disabled = false;
  status.textContent = "";
}

form.addEventListener("input", () => {
  revision++;
  result.hidden = true;
  status.textContent = "";
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  const submittedRevision = ++revision;
  const request = Object.fromEntries(new FormData(form));
  request.budget_max_vnd = Number(request.budget_max_vnd);
  button.disabled = true;
  result.hidden = true;
  status.textContent = "Đang kiểm tra giá, phí giao và tồn kho…";
  try {
    const response = await fetch("/demo-store/api/outfit", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(request),
    });
    if (!response.ok) throw new Error();
    const plan = await response.json();
    if (submittedRevision !== revision) return;
    if (plan.total_vnd === null) {
      status.textContent = plan.message;
      return;
    }
    const difference = plan.remaining_vnd === null
      ? `Vượt ${money.format(plan.over_budget_vnd)}.`
      : `Còn ${money.format(plan.remaining_vnd)} trong ngân sách.`;
    status.textContent = `${plan.message} ${difference}`;
    heading.textContent = `Tổng bộ đồ ${money.format(plan.total_vnd)}`;
    items.replaceChildren(...plan.items.map(showItem));
    result.hidden = false;
  } catch {
    if (submittedRevision === revision) status.textContent = "Chưa kiểm tra được bộ đồ. Bạn có thể thử lại.";
  } finally {
    button.disabled = false;
  }
});

getSizes().catch(() => { status.textContent = "Chưa tải được size. Hãy làm mới trang."; });
