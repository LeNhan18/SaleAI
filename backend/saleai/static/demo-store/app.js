"use strict";
const $ = (selector, root = document) => root.querySelector(selector);
const money = value => typeof value !== "number"
  ? "Chưa xác minh" : new Intl.NumberFormat("vi-VN", {style:"currency",currency:"VND"}).format(value);
const calendar = new Intl.DateTimeFormat("vi-VN", {dateStyle: "short", timeZone: "UTC"});
const dialog = $("#detail");
let products = [], category = "", selected = null, currentQuote = null, version = 0;
const comparison = $("#comparison");
const comparing = new Map();
let comparisonVersion = 0;
const priceFields = [
  ["Giá sản phẩm", "price_vnd"],
  ["Phí giao hàng", "shipping_fee_vnd"],
  ["Giảm giá được áp dụng", "applied_verified_discount_vnd"],
  ["Voucher MoMo được áp dụng (mô phỏng)", "applied_momo_voucher_vnd"],
  ["Tổng cả ship", "total_vnd"],
];

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function checkLine(check) {
  const labels = {pass:"Đạt", fail:"Không đạt", unverified:"Chưa xác minh"};
  return element("div", "check " + check.status, labels[check.status] + " · " + check.message);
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

function searchWords(text) {
  return text.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "")
    .replace(/đ/g, "d").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

function render() {
  const words = searchWords($("#search").value).split(" ").filter(Boolean);
  const rows = products.filter(product => {
    const text = searchWords([product.title, product.shop_name, product.color_label, product.material || ""].join(" "));
    return (!category || product.category === category) && words.every(word => text.includes(word));
  });
  const grid = $("#products"); grid.replaceChildren();
  $("#load-status").textContent = rows.length ? "Giá niêm yết bên dưới. Phí ship và ưu đãi hiển thị khi kiểm tra đơn." : "Chưa có sản phẩm phù hợp. Thử từ khóa hoặc danh mục khác.";
  for (const product of rows) {
    const card = $("#product-card").content.firstElementChild.cloneNode(true);
    $(".product-art", card).append(illustration(product));
    $(".shop", card).textContent = product.shop_name;
    $("h3", card).textContent = product.title;
    $(".variant", card).textContent = product.color_label;
    $(".price", card).textContent = money(product.price_vnd);
    if (product.trust) {
      const warning = element("span", "card-warning", product.trust.message);
      $(".card-body", card).insertBefore(warning, $(".card-action", card));
    }
    $(".card", card).addEventListener("click", () => openProduct(product));
    const toggle = $(".compare-toggle", card);
    toggle.dataset.offerId = product.offer_id;
    toggle.addEventListener("click", () => toggleCompare(product));
    grid.append(card);
  }
  refreshCompareButtons();
}

function refreshCompareButtons() {
  for (const button of document.querySelectorAll(".compare-toggle")) {
    const chosen = comparing.has(button.dataset.offerId);
    button.setAttribute("aria-pressed", String(chosen));
    button.textContent = chosen ? "Bỏ so sánh" : "Thêm so sánh";
    const card = button.closest(".product-card");
    button.setAttribute("aria-label", [button.textContent, $("h3", card).textContent, $(".variant", card).textContent].join(" · "));
    button.disabled = !chosen && comparing.size >= 3;
  }
  const tray = $("#compare-tray");
  tray.hidden = comparing.size === 0;
  tray.textContent = `So sánh sản phẩm (${comparing.size}/3)`;
}

function toggleCompare(product) {
  if (comparing.has(product.offer_id)) comparing.delete(product.offer_id);
  else if (comparing.size < 3) comparing.set(product.offer_id, product);
  refreshCompareButtons();
  if (comparison.open) {
    if (comparing.size) showCompareSetup();
    else comparison.close();
  }
}

function clearComparison() {
  comparisonVersion++;
  $("#compare-result").replaceChildren();
  $("#compare-message").textContent = comparing.size < 2 ? "Chọn thêm một sản phẩm trong cửa hàng để so sánh." : "";
  $("#compare-submit").disabled = comparing.size < 2;
}

function updateComparisonMode() {
  const useFit = $("#compare-mode").value === "fit";
  $("#compare-size").required = !useFit;
  $("#compare-size").disabled = useFit;
  const fields = $("#compare-fit-fields");
  fields.hidden = !useFit;
  fields.disabled = !useFit;
  $("#compare-fit-note").textContent = useFit
    ? "Mỗi sản phẩm được đối chiếu bảng size riêng. Số đo được xóa khi đóng so sánh."
    : "Độ vừa cần được kiểm tra riêng với số đo của bạn.";
  if (!useFit) {
    for (const input of fields.querySelectorAll("input")) input.value = "";
  }
}

function showCompareSetup() {
  clearComparison();
  const list = $("#compare-list");
  list.replaceChildren();
  const sizes = new Set();
  for (const product of comparing.values()) {
    const label = product.title + " · " + product.color_label;
    const remove = element("button", "compare-chip", label + " ×");
    remove.type = "button";
    remove.setAttribute("aria-label", "Bỏ " + label);
    remove.addEventListener("click", () => toggleCompare(product));
    list.append(remove);
    for (const size of product.sizes) sizes.add(size);
  }
  const selector = $("#compare-size");
  const previous = selector.value;
  selector.replaceChildren(new Option("Chọn size", ""), ...Array.from(sizes, size => new Option(size, size)));
  if (sizes.has(previous)) selector.value = previous;
  const supportsFit = Array.from(comparing.values()).every(product => ["ao_so_mi", "ao_thun"].includes(product.category));
  $("#compare-mode option[value=fit]").disabled = !supportsFit;
  if (!supportsFit) $("#compare-mode").value = "size";
  updateComparisonMode();
  if (!comparison.open) comparison.showModal();
}

function renderComparison(result) {
  const table = element("table", "compare-table");
  table.setAttribute("aria-label", result.size ? "Đối chiếu các biến thể theo size " + result.size : "Đối chiếu áo theo số đo cơ thể");
  const header = table.createTHead().insertRow();
  const heading = element("th", "", "Sản phẩm");
  heading.scope = "col";
  header.append(heading);
  for (const item of result.items) {
    const cell = element("th", "", item.title + " · " + item.color_label);
    cell.scope = "col";
    cell.append(element("small", "shop", item.shop_name));
    if (result.verdict.preferred_offer_ids.includes(item.offer_id)) cell.append(element("span", "preferred", "Ưu tiên"));
    header.append(cell);
  }
  const body = table.createTBody();
  function row(label, display) {
    const line = body.insertRow();
    const field = element("th", "", label);
    field.scope = "row";
    line.append(field);
    for (const item of result.items) line.insertCell().textContent = display(item);
  }
  for (const [label, key] of priceFields) row(label, item => money(item[key]));
  row("Size đối chiếu", item => item.selected_size ?? result.size ?? "Chưa xác minh");
  if (!result.size) row("Độ vừa theo bảng shop", item => item.fit_check?.message || "Chưa xác minh");
  row("Tồn kho", item => item.stock.message);
  row("Dự kiến giao", item => item.eta_from && item.eta_to
    ? calendar.formatRange(new Date(item.eta_from), new Date(item.eta_to)) : "Chưa xác minh");
  row("Đổi trả", item => item.return_days === null ? "Chưa xác minh" : item.return_days + " ngày");
  row("Cảnh báo", item => item.trust?.message || "Chưa ghi nhận cảnh báo");
  $("#compare-result").replaceChildren(table);
}

async function compareProducts(event) {
  event.preventDefault();
  const token = ++comparisonVersion;
  const button = $("#compare-submit");
  $("#compare-result").replaceChildren();
  $("#compare-message").textContent = "Đang kiểm tra các lựa chọn…";
  button.disabled = true;
  try {
    const body = {
      offer_ids: Array.from(comparing.keys()), priority: $("#compare-priority").value,
      size: $("#compare-mode").value === "fit" ? null : $("#compare-size").value,
    };
    if ($("#compare-mode").value === "fit") body.fit_profile = readFitProfile($("#compare-form"));
    const result = await api("compare", body);
    if (token !== comparisonVersion || !comparison.open) return;
    $("#compare-message").textContent = result.verdict.message;
    renderComparison(result);
  } catch (error) {
    if (token === comparisonVersion) $("#compare-message").textContent = error.message;
  } finally {
    if (token === comparisonVersion) button.disabled = false;
  }
}

function readFitProfile(form) {
  if (!form.checkValidity()) {
    const panel = form.closest("details");
    if (panel) panel.open = true;
    form.reportValidity();
    throw new Error("Kiểm tra lại các số đo để thử size.");
  }
  return {
    chest_cm: form.elements.chest_cm.valueAsNumber,
    shoulder_cm: form.elements.shoulder_cm.value === "" ? null : form.elements.shoulder_cm.valueAsNumber,
    fit: form.elements.fit.value,
  };
}

function fitPanel(product, sizeSelect, invalidateQuote) {
  const panel = element("details", "fit-panel");
  const form = element("form");
  form.id = "fit-form";
  form.autocomplete = "off";
  const fields = element("div", "fit-fields");
  const choices = element("select");
  choices.name = "fit";
  for (const [value, label] of [["regular", "Vừa"], ["om", "Ôm"], ["rong", "Rộng"]]) {
    choices.add(new Option(label, value));
  }
  for (const [name, label] of [["chest_cm", "Vòng ngực (cm)"], ["shoulder_cm", "Rộng vai (cm, tùy chọn)"]]) {
    const field = element("label", "field", label);
    const input = element("input");
    input.name = name;
    input.type = "number";
    input.inputMode = "decimal";
    input.step = "any";
    input.min = "0";
    input.required = name === "chest_cm";
    field.append(input);
    fields.append(field);
  }
  const fitLabel = element("label", "field", "Form áo");
  fitLabel.append(choices);
  fields.append(fitLabel);
  const check = element("button", "fit-action", "Đối chiếu bảng size");
  check.type = "submit";
  const report = element("div");
  report.setAttribute("role", "status");
  form.append(fields, check);
  panel.append(element("summary", "", "Thử size áo theo số đo"), form, report);
  let revision = 0;
  function invalidateFit() {
    revision++;
    report.replaceChildren();
    check.disabled = false;
    invalidateQuote();
  }
  form.addEventListener("input", invalidateFit);
  form.addEventListener("change", invalidateFit);
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const token = ++revision;
    const isCurrent = () => revision === token && dialog.open && panel.isConnected;
    check.disabled = true;
    report.textContent = "Đang đối chiếu bảng size…";
    try {
      const result = await api("fit", {offer_id: product.offer_id, fit_profile: readFitProfile(form)});
      if (!isCurrent()) return;
      report.replaceChildren(checkLine(result.fit_check));
      if (result.stock) report.append(checkLine(result.stock));
      if (result.size_checks?.length) report.append(fitEvidencePanel(result.size_checks));
      if (result.recommended_size && result.fit_check.status === "pass" && result.stock?.status === "pass") {
        const apply = element("button", "fit-action", "Chọn size " + result.recommended_size);
        apply.type = "button";
        apply.addEventListener("click", () => {
          sizeSelect.value = result.recommended_size;
          sizeSelect.dispatchEvent(new Event("change"));
          sizeSelect.focus();
        });
        report.append(apply);
      }
    } catch (error) {
      if (isCurrent()) report.textContent = error.message;
    } finally {
      if (isCurrent()) check.disabled = false;
    }
  });
  return panel;
}

function fitEvidencePanel(items) {
  const panel = element("details", "fit-evidence");
  panel.append(element("summary", "", "Vì sao chọn size này?"));
  const table = element("table", "size-chart-table");
  table.append(element("caption", "", "Đối chiếu số đo và tồn kho theo từng size của shop"));
  const header = table.createTHead().insertRow();
  for (const label of ["Size", "Độ vừa", "Tồn kho"]) {
    const cell = element("th", "", label);
    cell.scope = "col";
    header.append(cell);
  }
  const body = table.createTBody();
  for (const item of items) {
    const row = body.insertRow();
    const label = element("th", "", item.size + (item.recommended ? " · Theo số đo" : ""));
    label.scope = "row";
    row.append(label);
    row.insertCell().append(checkLine(item.fit_check));
    row.insertCell().append(checkLine(item.stock));
  }
  const scroll = element("div", "size-chart-scroll");
  scroll.append(table);
  panel.append(scroll);
  return panel;
}

function sizeChartPanel(chart) {
  if (!chart?.rows?.length) return element("p", "muted", "Shop chưa cung cấp bảng size.");
  const panel = element("details", "fit-panel");
  panel.append(element("summary", "", "Bảng size của shop"));
  const table = element("table", "size-chart-table");
  const kind = chart.measure_type === "garment" ? "Số đo trang phục" : "Số đo cơ thể";
  table.append(element("caption", "", kind + " · Đơn vị cm"));
  const columns = [
    ["chest_cm", "Vòng ngực"], ["waist_cm", "Vòng eo"], ["shoulder_cm", "Rộng vai"], ["length_cm", "Dài áo"],
  ].filter(([key]) => chart.rows.some(row => row[key] !== null && row[key] !== undefined));
  const header = table.createTHead().insertRow();
  for (const label of ["Size", ...columns.map(([, label]) => label)]) {
    const cell = element("th", "", label);
    cell.scope = "col";
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of chart.rows) {
    const line = body.insertRow();
    const label = element("th", "", row.size);
    label.scope = "row";
    line.append(label);
    for (const [key] of columns) line.insertCell().textContent = row[key] ?? "Chưa có";
  }
  const scroll = element("div", "size-chart-scroll");
  scroll.append(table);
  panel.append(scroll);
  return panel;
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
  info.append(sizeChartPanel(product.size_chart));
  const supportsFit = ["ao_so_mi", "ao_thun"].includes(product.category);
  if (supportsFit) info.append(fitPanel(product, sizeSelect, invalidate));
  const budgetLabel = element("label", "field", "Ngân sách cả ship (VND, tùy chọn)");
  const budgetInput = element("input"); budgetInput.id = "budget"; budgetInput.type = "number"; budgetInput.min = "0"; budgetInput.step = "1"; budgetInput.placeholder = "Ví dụ: 500000";
  budgetLabel.append(budgetInput); info.append(budgetLabel);
  if (!supportsFit) info.append(element("p", "muted", "Size do bạn chọn. Cửa hàng chưa có số đo để xác nhận độ vừa."));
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
  const body = {offer_id:selected.offer_id, size, budget_max_vnd:budget};
  const fitForm = $("#fit-form");
  if (fitForm && [fitForm.elements.chest_cm, fitForm.elements.shoulder_cm].some(input => input.value !== "" || input.validity.badInput)) {
    body.fit_profile = readFitProfile(fitForm);
  }
  return body;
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
  for (const [label, key] of priceFields) {
    const row = element("div", key === "total_vnd" ? "money-row total" : "money-row"); row.append(element("span", "", label), element("span", "", money(result[key]))); box.append(row);
  }
  for (const check of result.checks) box.append(checkLine(check));
  box.append(element("p", "notice", result.notice));
  if (result.can_confirm) {const button = element("button", "primary full", "Xác nhận đơn mô phỏng"); button.addEventListener("click", confirmOrder); box.append(button);}
  else box.append(element("p", "error", "Chưa thể xác nhận. Xem các điều kiện trên phiếu."));
}

async function confirmOrder(event) {
  const snapshot = currentQuote; if (!snapshot) return;
  const token = ++version, button = event.currentTarget; button.disabled = true;
  $("#order-error").textContent = "";
  try {
    const result = await api("confirm", {
      ...snapshot.body,
      expected_total_vnd: snapshot.result.total_vnd,
      expected_price_fingerprint: snapshot.result.price_fingerprint,
    });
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
$("#compare-tray").addEventListener("click", showCompareSetup);
$("#compare-close").addEventListener("click", () => comparison.close());
$("#compare-form").addEventListener("submit", compareProducts);
$("#compare-form").addEventListener("input", clearComparison);
$("#compare-form").addEventListener("change", () => {updateComparisonMode(); clearComparison();});
comparison.addEventListener("close", () => {
  // Sự kiện close được xếp hàng. Hộp thoại có thể đã mở lại cho lượt mới.
  if (!comparison.open) {
    $("#compare-form").reset();
    updateComparisonMode();
    clearComparison();
  }
});
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  version++;
  currentQuote = null;
  selected = null;
  $("#detail-content").replaceChildren();
});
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
