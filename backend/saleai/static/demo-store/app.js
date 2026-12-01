"use strict";
const $ = (selector, root = document) => root.querySelector(selector);
const money = value => value === null ? "Chưa xác minh" : new Intl.NumberFormat("vi-VN", {style:"currency",currency:"VND"}).format(value);
const dialog = $("#detail");
let products = [], category = "", selected = null, currentQuote = null, version = 0;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function illustration(product) {
  const colors = {trang:"#fffdf7",xanh_nhat:"#98c7dc",xanh_navy:"#334c73",den:"#3e454c",xam:"#a5afb6",be:"#d2ba97",hong:"#deaeb8"};
  const fill = colors[product.color] || "#afc6b0";
  const trousers = ["quan_tay", "quan_jean"].includes(product.category);
  const dress = product.category === "vay";
  const path = trousers ? "M65 35H155L170 205H124L109 94L97 205H50Z" : dress ? "M90 30L75 47L90 94L48 203H170L128 94L142 47L126 30L109 47Z" : "M80 36L43 52L16 98L52 118L69 91V202H151V91L168 118L204 98L177 52L140 36L110 49Z";
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 220 230"); svg.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS(svg.namespaceURI, "path");
  shape.setAttribute("d", path); shape.setAttribute("fill", fill); shape.setAttribute("stroke", "#233d4855"); shape.setAttribute("stroke-width", "1.5"); svg.append(shape);
  if (!trousers && !dress) {
    const seam = document.createElementNS(svg.namespaceURI, "path");
    seam.setAttribute("d", "M80 36L97 64L110 49L123 64L140 36M110 65V202M69 191H151");
    seam.setAttribute("stroke", "#233d4840"); seam.setAttribute("fill", "none"); svg.append(seam);
  }
  return svg;
}

async function api(path, body) {
  const response = await fetch("/demo-store/api/" + path, body === undefined ? {cache:"no-store"} : {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Không xử lý được yêu cầu.");
  return data;
}

function render() {
  const text = $("#search").value.trim().toLocaleLowerCase("vi");
  const rows = products.filter(p => (!category || p.category === category) && `${p.title} ${p.shop_name} ${p.color_label}`.toLocaleLowerCase("vi").includes(text));
  const grid = $("#products"); grid.replaceChildren();
  $("#load-status").textContent = rows.length ? "Giá niêm yết bên dưới. Phí ship và ưu đãi hiển thị khi kiểm tra đơn." : "Chưa có sản phẩm phù hợp. Thử từ khóa hoặc danh mục khác.";
  for (const product of rows) {
    const card = $("#product-card").content.firstElementChild.cloneNode(true);
    $(".product-art", card).append(illustration(product));
    $(".shop", card).textContent = product.shop_name;
    $("h3", card).textContent = product.title;
    $(".variant", card).textContent = product.color_label;
    $(".price", card).textContent = money(product.price_vnd);
    card.addEventListener("click", () => openProduct(product)); grid.append(card);
  }
}

function openProduct(product) {
  version++; selected = product; currentQuote = null;
  const content = $("#detail-content"); content.replaceChildren();
  const layout = element("div", "detail-grid");
  const visual = element("div", "product-art"); visual.append(illustration(product));
  const info = element("div");
  info.append(element("span", "shop", product.shop_name), element("h2", "", product.title), element("p", "muted", product.material || "Chưa có thông tin chất liệu"), element("strong", "price", money(product.price_vnd)));
  const colorLabel = element("label", "field", "Màu sắc");
  const colorSelect = element("select"); colorSelect.id = "color";
  for (const variant of products.filter(p => p.product_id === product.product_id)) {
    const option = element("option", "", variant.color_label); option.value = variant.offer_id;
    option.selected = variant.offer_id === product.offer_id; colorSelect.append(option);
  }
  colorSelect.addEventListener("change", () => openProduct(products.find(p => p.offer_id === colorSelect.value)));
  colorLabel.append(colorSelect); info.append(colorLabel);
  const sizeLabel = element("label", "field", "Chọn size");
  const sizeSelect = element("select"); sizeSelect.id = "size";
  const placeholder = element("option", "", "Chọn size của bạn"); placeholder.value = ""; sizeSelect.append(placeholder);
  for (const size of product.sizes) {const option = element("option", "", size); option.value = size; sizeSelect.append(option);}
  sizeLabel.append(sizeSelect); info.append(sizeLabel);
  const budgetLabel = element("label", "field", "Ngân sách cả ship (VND, tùy chọn)");
  const budgetInput = element("input"); budgetInput.id = "budget"; budgetInput.type = "number"; budgetInput.min = "0"; budgetInput.step = "1"; budgetInput.placeholder = "Ví dụ: 500000";
  budgetLabel.append(budgetInput); info.append(budgetLabel);
  info.append(element("p", "muted", "Size do bạn chọn. Cửa hàng chưa có số đo để xác nhận độ vừa."));
  const inspect = element("button", "primary full", "Kiểm tra đơn"); inspect.type = "button"; inspect.addEventListener("click", inspectOrder); info.append(inspect);
  const message = element("p", "error"); message.id = "order-error"; message.setAttribute("role", "alert"); info.append(message);
  layout.append(visual, info); content.append(layout);
  const quoteBox = element("div", "quote"); quoteBox.id = "quote"; quoteBox.setAttribute("aria-live", "polite"); quoteBox.hidden = true; content.append(quoteBox);
  function invalidate() {version++; currentQuote = null; quoteBox.hidden = true; message.textContent = ""; inspect.disabled = false; inspect.textContent = "Kiểm tra đơn";}
  sizeSelect.addEventListener("change", invalidate); budgetInput.addEventListener("input", invalidate);
  if (!dialog.open) dialog.showModal();
}

function requestBody() {
  const size = $("#size").value, raw = $("#budget").value;
  if (!size) throw new Error("Hãy chọn size trước khi kiểm tra đơn.");
  const budget = raw === "" ? null : Number(raw);
  if (budget !== null && (!Number.isSafeInteger(budget) || budget < 0)) throw new Error("Ngân sách cần là số nguyên VND không âm.");
  return {offer_id:selected.offer_id, size, budget_max_vnd:budget};
}

async function inspectOrder(event) {
  const button = event.currentTarget, message = $("#order-error");
  let body; try {body = requestBody();} catch(error) {message.textContent = error.message; return;}
  const token = ++version; currentQuote = null; $("#quote").hidden = true; message.textContent = ""; button.disabled = true; button.textContent = "Đang kiểm tra…";
  try {const result = await api("quote", body); if (token !== version || !dialog.open) return; currentQuote = {result, body}; renderQuote(result);}
  catch(error) {if (token === version) message.textContent = error.message;}
  finally {if (token === version) {button.disabled = false; button.textContent = "Kiểm tra lại đơn";}}
}

function renderQuote(result) {
  const box = $("#quote"); box.replaceChildren(); box.hidden = false;
  box.append(element("h2", "", "Phiếu mua mô phỏng"));
  for (const [label, value] of [["Giá sản phẩm",result.price_vnd],["Phí giao hàng",result.shipping_fee_vnd],["Giảm giá đã xác minh",result.verified_discount_vnd],["Voucher MoMo mô phỏng",result.momo_voucher_vnd],["Tổng thanh toán mô phỏng",result.total_vnd]]) {
    const row = element("div", label.startsWith("Tổng") ? "money-row total" : "money-row"); row.append(element("span", "", label), element("span", "", money(value))); box.append(row);
  }
  const statuses = {pass:"Đạt",fail:"Không đạt",unverified:"Chưa xác minh"};
  for (const check of result.checks) box.append(element("div", "check " + check.status, `${statuses[check.status]} · ${check.message}`));
  box.append(element("p", "notice", result.notice));
  if (result.can_confirm) {const button = element("button", "primary full", "Xác nhận đơn mô phỏng"); button.addEventListener("click", confirmOrder); box.append(button);}
  else box.append(element("p", "error", "Chưa thể xác nhận. Chọn biến thể còn hàng, có phí ship và nằm trong ngân sách."));
}

async function confirmOrder(event) {
  const snapshot = currentQuote; if (!snapshot) return;
  const token = ++version, button = event.currentTarget; button.disabled = true;
  $("#order-error").textContent = "";
  try {
    const result = await api("confirm", {...snapshot.body,expected_total_vnd:snapshot.result.total_vnd});
    if (token !== version || !dialog.open) return;
    currentQuote = null;
    const success = element("div", "success"); success.setAttribute("role", "status");
    success.append(element("h2", "", "Đã tạo đơn mô phỏng"), element("p", "", result.order_id), element("p", "", "Tổng: " + money(result.quote.total_vnd)), element("p", "", result.quote.notice));
    $("#quote").replaceChildren(success);
  } catch(error) {
    if (token === version) {currentQuote = null; $("#quote").hidden = true; $("#order-error").textContent = error.message + " Bấm Kiểm tra lại đơn để cập nhật.";}
  }
}

$("#close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => {version++; currentQuote = null;});
$("#search").addEventListener("input", render);
for (const button of document.querySelectorAll("[data-category]")) button.addEventListener("click", () => {
  category = button.dataset.category;
  for (const tab of document.querySelectorAll("[data-category]")) {tab.classList.toggle("active", tab === button); tab.setAttribute("aria-pressed", String(tab === button));}
  render();
});
api("catalog").then(data => {
  products = data.products; render();
  const params = new URLSearchParams(location.search);
  const target = products.find(p => p.offer_id === params.get("offer_id") || p.product_id === params.get("product_id"));
  if (target) openProduct(target);
}).catch(error => {$("#load-status").textContent = "Không mở được cửa hàng: " + error.message;});
