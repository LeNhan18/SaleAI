const { chromium } = require("playwright");
const { execFileSync } = require("child_process");
const fs = require("fs");
const path = require("path");

const BASE = process.env.BASE_URL || "http://localhost:3005";
const VIDEO_DIR = path.resolve(__dirname, "..", "..", "demo-video");
const OUT = path.join(VIDEO_DIR, "raw");
const MP4 = path.join(VIDEO_DIR, process.env.OUT_NAME || "saleai-demo.mp4");
const W = 390;
const H = 844;

const overlayInit = () => {
  const ensure = () => {
    if (document.getElementById("__rec_style")) return;
    const s = document.createElement("style");
    s.id = "__rec_style";
    s.textContent = `
      #__cap{position:fixed;left:12px;right:12px;bottom:18px;z-index:2147483646;pointer-events:none;
        background:linear-gradient(135deg,rgba(165,0,100,.94),rgba(214,22,128,.94));color:#fff;
        font:600 15px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif;padding:12px 14px;border-radius:16px;
        box-shadow:0 10px 30px rgba(120,0,70,.35);opacity:0;transform:translateY(10px);transition:all .35s ease}
      #__cap.on{opacity:1;transform:none}
      #__cap small{display:block;font-weight:500;opacity:.85;font-size:12px;margin-bottom:2px;letter-spacing:.04em;text-transform:uppercase}
      .__tap{position:fixed;z-index:2147483647;pointer-events:none;width:46px;height:46px;margin:-23px 0 0 -23px;
        border-radius:50%;background:rgba(214,22,128,.35);border:3px solid rgba(214,22,128,.9);animation:__tap .7s ease-out forwards}
      @keyframes __tap{0%{transform:scale(.4);opacity:1}100%{transform:scale(1.6);opacity:0}}
      #__card{position:fixed;inset:0;z-index:2147483647;display:flex;flex-direction:column;align-items:center;justify-content:center;
        gap:14px;text-align:center;padding:32px;color:#fff;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;
        background:radial-gradient(circle at 30% 20%,#ff5fb2,#a50064 60%,#5c0038);transition:opacity .5s ease}
      #__card h1{font-size:34px;font-weight:800;margin:0;letter-spacing:-.02em}
      #__card p{font-size:16px;margin:0;opacity:.92;line-height:1.5}
      #__card .tag{font-size:12px;padding:6px 12px;border-radius:999px;background:rgba(255,255,255,.18);margin-top:8px}`;
    document.documentElement.appendChild(s);
  };
  window.__rec = {
    caption(step, text) {
      ensure();
      let c = document.getElementById("__cap");
      if (!c) {
        c = document.createElement("div");
        c.id = "__cap";
        document.body.appendChild(c);
      }
      c.classList.remove("on");
      setTimeout(() => {
        c.innerHTML = (step ? `<small>${step}</small>` : "") + text;
        c.classList.add("on");
      }, 180);
    },
    hideCaption() {
      const c = document.getElementById("__cap");
      if (c) c.classList.remove("on");
    },
    tap(x, y) {
      ensure();
      const t = document.createElement("div");
      t.className = "__tap";
      t.style.left = x + "px";
      t.style.top = y + "px";
      document.body.appendChild(t);
      setTimeout(() => t.remove(), 800);
    },
    card(html) {
      ensure();
      const c = document.createElement("div");
      c.id = "__card";
      c.innerHTML = html;
      document.body.appendChild(c);
    },
    hideCard() {
      const c = document.getElementById("__card");
      if (!c) return;
      c.style.opacity = "0";
      setTimeout(() => c.remove(), 550);
    },
  };
};

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const browser = await chromium.launch({
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"],
  });
  const context = await browser.newContext({
    viewport: { width: W, height: H },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    locale: "vi-VN",
    permissions: ["microphone"],
    recordVideo: { dir: OUT, size: { width: W * 2, height: H * 2 } },
  });
  await context.addInitScript(overlayInit);
  const page = await context.newPage();

  const cap = (step, text) => page.evaluate(([s, t]) => window.__rec.caption(s, t), [step, text]);
  const center = async (loc) => {
    await loc.evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "center" }));
    await sleep(700);
  };
  const tap = async (loc, opts = {}) => {
    await center(loc);
    const b = await loc.boundingBox();
    if (b) await page.evaluate(([x, y]) => window.__rec.tap(x, y), [b.x + b.width / 2, b.y + b.height / 2]);
    await sleep(250);
    await loc.click(opts);
  };
  const scrollBy = (dy) => page.evaluate((d) => window.scrollBy({ top: d, behavior: "smooth" }), dy);

  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  await page.evaluate(() =>
    window.__rec.card(
      `<h1>SaleAI</h1><p>Mua đúng ngay lần đầu.<br/>AI hiểu bạn muốn gì — hệ thống kiểm chứng điều đó có thật.</p>
       <span class="tag">Trợ lý mua sắm · MoMo Tech Contest 2026</span>
       <span class="tag">Bản mô phỏng: dữ liệu mẫu, shop hư cấu</span>`,
    ),
  );
  await sleep(4500);
  await page.evaluate(() => window.__rec.hideCard());
  await sleep(900);

  await cap("Bước 1 · Nói", "Chạm hình cầu và nói điều bạn muốn mua — không cần gõ, không cần đăng nhập.");
  await sleep(3200);

  let usedVoice = false;
  const useThis = page.getByRole("button", { name: "Dùng câu này" });
  const suggestion = () => tap(page.getByRole("button", { name: /Tìm áo phỏng vấn/ }));
  if (process.env.SKIP_VOICE !== "1") {
    const orb = page.getByRole("button", { name: "Chạm hoặc giữ để nói yêu cầu" }).first();
    try {
      await tap(orb);
      await page.getByRole("dialog", { name: "Chế độ giọng nói SaleAI" }).waitFor({ timeout: 4000 });
      await cap("Bước 1 · Nói", "“Tìm áo phỏng vấn, dưới 500 nghìn cả ship, nhận trước thứ Hai.”");
      await sleep(4200);
      await tap(page.getByRole("button", { name: "Dừng & xử lý" }));
      await useThis.waitFor({ timeout: 10000 });
      usedVoice = true;
    } catch {
      const typing = page.getByRole("button", { name: "Chuyển sang gõ chữ" });
      if (await typing.isVisible().catch(() => false)) await typing.click();
    }
  }
  if (!usedVoice) {
    await suggestion();
    await useThis.waitFor({ timeout: 10000 });
  }
  await sleep(500);
  await cap("Bước 1 · Nói", usedVoice
    ? "Giọng nói thành chữ ngay dưới hình cầu. Nghe sai? Chạm để sửa trước khi dùng."
    : "Câu yêu cầu hiện ngay dưới hình cầu, chạm để sửa trước khi dùng.");
  await sleep(3800);

  await tap(page.getByRole("button", { name: "Dùng câu này" }));
  await cap("Bước 2 · AI hiểu ý định", "AI tách câu nói thành điều kiện: áo sơ mi · phỏng vấn · ≤ 500.000đ cả ship · nhận trước thứ Hai.");
  await page.getByRole("region", { name: "Kết quả kiểm chứng" }).waitFor({ timeout: 15000 });
  await sleep(1200);
  const chips = page.getByRole("region", { name: "Điều kiện đang lọc" }).or(page.locator('[aria-label="Điều kiện đang lọc"]')).first();
  await center(chips);
  await sleep(1500);
  await cap("Bước 2 · AI hiểu ý định", "Màu bạn chưa nói → AI gợi ý “Trắng” cho áo phỏng vấn và ghi rõ là gợi ý. Chạm chip để sửa.");
  await sleep(4500);

  const results = page.getByRole("region", { name: "Kết quả kiểm chứng" });
  await center(results);
  await cap("Bước 3 · Kiểm chứng", "Chỉ hiện mẫu đạt mọi điều kiện. Giá hiển thị là tổng tiền đến tay, đã cộng phí ship.");
  await sleep(4200);

  const trust = page.getByRole("button", { name: /Vì sao SaleAI khác chatbot/ });
  if (await trust.count()) {
    await tap(trust);
    await cap("Bước 3 · Kiểm chứng", "Chatbot thường đoán size, quên ship. SaleAI so số đo với đúng bảng size của từng shop.");
    await sleep(4500);
  }

  const why = page.getByRole("button", { name: "Vì sao?" }).first();
  await tap(why);
  await sleep(600);
  const hideChecks = page.getByRole("button", { name: "Ẩn chi tiết kiểm tra" }).first();
  await hideChecks.evaluate((el) => el.scrollIntoView({ behavior: "smooth", block: "start" }));
  await sleep(600);
  await scrollBy(-90);
  await cap("Bước 3 · Kiểm chứng", "Mỗi kết luận có bằng chứng: tổng tiền, size theo bảng size shop, tồn kho đúng màu × size, ngày giao.");
  await sleep(5500);

  const rejectedBtn = page.getByRole("button", { name: /Xem \d+ mẫu bị loại/ });
  await tap(rejectedBtn);
  await sleep(700);
  await scrollBy(320);
  await cap("Bước 3 · Kiểm chứng", "Mẫu bị loại nói rõ lý do: 459.000đ + ship 55.000đ = 514.000đ vượt ngân sách; size XL màu trắng đã hết.");
  await sleep(6000);

  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "smooth" }));
  await sleep(1200);
  await cap("Bước 4 · Đổi ý giữa chừng", "Đổi ý bằng một câu — SaleAI chỉ đổi đúng điều bạn nói, giữ nguyên mọi điều kiện khác.");
  const input = page.locator("#shop-text-input");
  await tap(input);
  await input.pressSequentially("Đổi sang xanh nhạt, giữ mọi thứ khác", { delay: 70 });
  await sleep(700);
  await tap(page.getByRole("button", { name: "Tìm", exact: true }));
  await sleep(1400);
  await center(chips);
  await cap("Bước 4 · Đổi ý giữa chừng", "Chỉ chip màu nháy sáng: Trắng → Xanh nhạt. Ngân sách, hạn giao, số đo giữ nguyên.");
  await sleep(4500);

  await center(results);
  await cap("Bước 4 · Đổi ý giữa chừng", "Còn 2 mẫu đạt. Ưu đãi MoMo được trừ thẳng vào tổng tiền đến tay.");
  await sleep(4500);

  await tap(page.getByRole("button", { name: /Kiểm tra & mua/ }).first());
  await cap("Bước 5 · Kiểm tra lại trước khi mua", "Trước khi mở trang chốt đơn, SaleAI kiểm tra lại giá và tồn kho lần cuối.");
  await page.getByText(/Mở trên sàn|Mở trang mua/).first().waitFor({ timeout: 10000 });
  await sleep(1000);
  await cap("Bước 5 · Kiểm tra lại trước khi mua", "Giá không đổi, size L vẫn còn → yên tâm mở trang mua.");
  await sleep(4800);

  await tap(page.getByRole("button", { name: "Quay lại danh sách" }));
  await page.evaluate(() => history.replaceState(null, "", "/?drift=1"));
  await sleep(800);
  await tap(page.getByRole("button", { name: /Kiểm tra & mua/ }).first());
  await cap("Bước 5 · Kiểm tra lại trước khi mua", "Nếu shop vừa đổi giá thì sao?");
  await page.getByText(/419\.000/).first().waitFor({ timeout: 10000 });
  await sleep(600);
  await cap("Bước 5 · Kiểm tra lại trước khi mua", "SaleAI báo ngay: 399.000đ → 419.000đ, tính lại tổng tiền, vẫn trong ngân sách.");
  await sleep(5500);
  await tap(page.getByRole("button", { name: "Quay lại danh sách" }));
  await sleep(600);

  await page.goto(BASE + "/profile", { waitUntil: "networkidle" });
  await cap("Quyền riêng tư", "Hồ sơ số đo chỉ lưu khi bạn bảo, không cần đăng ký, xoá toàn bộ bằng một nút.");
  await sleep(3500);
  await scrollBy(500);
  await sleep(3500);

  await page.evaluate(() => window.__rec.hideCaption());
  await page.evaluate(() =>
    window.__rec.card(
      `<h1>SaleAI</h1><p><b>AI hiểu bạn.</b><br/>Code kiểm chứng sự thật.</p>
       <p style="font-size:14px">Đúng size · Đúng tổng tiền · Kịp ngày nhận · Còn đúng biến thể</p>
       <span class="tag">Trợ lý mua sắm · MoMo Tech Contest 2026</span>`,
    ),
  );
  await sleep(4500);

  const video = page.video();
  await context.close();
  await browser.close();
  const webm = await video.path();
  try {
    execFileSync("ffmpeg", ["-v", "error", "-y", "-i", webm, "-c:v", "libx264", "-preset", "slow", "-crf", "20",
      "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart", MP4], { stdio: "inherit" });
    fs.rmSync(webm);
    console.log("MP4: " + MP4);
  } catch {
    console.log("Không chạy được ffmpeg, giữ bản WebM: " + webm);
  }
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
