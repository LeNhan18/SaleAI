// Chạy với production build mock đang phục vụ ở localhost:3105.
// Dùng Playwright có sẵn trong tools/record-demo; không lưu ảnh, audio, video hay trace.
const { chromium } = require('../../tools/record-demo/node_modules/playwright');
const assert = require('node:assert/strict');
const base = process.env.SALEAI_TEST_BASE_URL || 'http://localhost:3105';
if (!['localhost', '127.0.0.1'].includes(new URL(base).hostname)) throw new Error('Chỉ chạy kiểm thử account mock trên localhost.');
(async () => {
  const browser = await chromium.launch({ channel: 'chrome', headless: true });
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'vi-VN', serviceWorkers: 'block' });
  const page = await context.newPage(); page.setDefaultTimeout(15000);
  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.enable'); await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });
  let step = 'bootstrap', checks = 0, externalCalls = 0, pageErrors = 0;
  page.on('pageerror', () => pageErrors++);
  await context.route('**/*', route => {
    if (new URL(route.request().url()).origin === new URL(base).origin) return route.continue();
    externalCalls++; return route.abort();
  });
  await page.addInitScript(() => {
    window.__accountQA = { mic: 0, stops: 0, contexts: [] };
    navigator.mediaDevices.getUserMedia = async () => {
      const qa = window.__accountQA; qa.mic++;
      const audio = new AudioContext(); qa.contexts.push(audio);
      const oscillator = audio.createOscillator(), gain = audio.createGain(), destination = audio.createMediaStreamDestination();
      gain.gain.value = 0.0005; oscillator.connect(gain); gain.connect(destination); oscillator.start(); await audio.resume();
      for (const track of destination.stream.getTracks()) {
        const original = track.stop.bind(track); track.stop = () => { qa.stops++; original(); };
      }
      return destination.stream;
    };
  });
  const accountLink = () => page.getByRole('navigation').getByRole('link').last();
  async function login(username, mode) {
    await page.locator('#account-username').waitFor();
    await page.getByRole('button', { name: mode === 'register' ? 'Đăng ký' : 'Đăng nhập', exact: true }).click();
    await page.locator('#account-username').fill(username);
    await page.locator('#account-password').fill('synthetic-password-value');
    await page.getByRole('button', { name: mode === 'register' ? 'Tạo tài khoản' : 'Đăng nhập tài khoản', exact: true }).click();
    await page.locator('#account-balance').waitFor();
  }
  try {
    await page.goto(base, { waitUntil: 'networkidle' }); await page.locator('#shop-text-input').waitFor();
    step = 'register'; await accountLink().click(); await login('qa_account_a', 'register'); checks++;
    step = 'balance'; await page.locator('#account-balance').fill('1000000');
    await page.getByRole('button', { name: 'Lưu số dư', exact: true }).click();
    await page.getByText('Đã lưu số dư tự khai báo. Không có giao dịch hay trừ tiền.', { exact: true }).waitFor(); checks++;
    step = 'profile'; await page.getByRole('link', { name: 'Sửa số đo, chiều cao và cân nặng', exact: true }).click();
    for (const [label, value] of [['Ngực (cm)', '90'], ['Chiều cao (cm)', '170'], ['Cân nặng (kg)', '60']]) await page.getByLabel(label, { exact: true }).fill(value);
    await page.getByRole('button', { name: 'Lưu hồ sơ số đo', exact: true }).click();
    await page.getByText('Đã lưu hồ sơ số đo của bạn.', { exact: true }).waitFor(); checks++;
    step = 'search'; await page.getByRole('link', { name: 'SaleAI', exact: true }).click();
    await page.locator('#shop-text-input').fill('Tìm áo sơ mi trắng dưới 500 nghìn'); await page.locator('#shop-text-input').press('Enter');
    await page.locator('article').first().waitFor(); checks++;
    step = 'prepare'; await page.locator('article').first().getByRole('button', { name: 'Kiểm tra & mua', exact: true }).click();
    await page.getByRole('dialog').getByRole('button', { name: 'Chuẩn bị phiếu đơn', exact: true }).click();
    await page.getByRole('dialog').getByRole('heading', { name: 'Phiếu đơn mô phỏng', exact: true }).waitFor();
    await page.getByRole('button', { name: 'Đóng bảng kiểm tra lại', exact: true }).click(); checks++;
    step = 'self-report'; await accountLink().click();
    await page.getByRole('button', { name: 'Tôi xác nhận đã mua', exact: true }).click();
    await page.locator('input[id^="paid-"]').fill('100000'); await page.getByRole('button', { name: 'Lưu xác nhận tự khai', exact: true }).click();
    await page.getByText('Đã mua — do bạn tự xác nhận', { exact: true }).waitFor();
    assert.equal(await page.locator('#account-balance').inputValue(), '1000000'); checks++;
    step = 'replay'; await page.getByRole('button', { name: 'Tìm lại với điều kiện này', exact: true }).click();
    await page.locator('article').first().waitFor(); assert.equal(new URL(page.url()).search, '');
    await accountLink().click(); await page.getByRole('button', { name: 'Tìm lại với điều kiện này', exact: true }).nth(1).waitFor(); checks++;
    step = 'stable-focus'; await page.locator('#account-balance').fill('2000000');
    await page.evaluate(() => window.dispatchEvent(new Event('focus'))); await page.waitForTimeout(200);
    assert.equal(await page.locator('#account-balance').inputValue(), '2000000'); checks++;
    step = 'peer-reset'; const peer = await context.newPage(); await peer.goto(base, { waitUntil: 'networkidle' });
    await peer.evaluate(() => { window.__authMessages = []; window.__qaChannel = new BroadcastChannel('saleai-auth'); window.__qaChannel.onmessage = event => window.__authMessages.push(Object.keys(event.data).sort()); window.__qaChannel.postMessage({ type: 'changed', nonce: crypto.randomUUID() }); });
    await page.waitForFunction(() => document.querySelector('#account-balance')?.value === '1000000');
    await peer.waitForTimeout(200); assert.equal(await peer.evaluate(() => window.__authMessages.length), 0); checks++;
    step = 'logout-mic'; await page.bringToFront(); await page.getByRole('link', { name: 'SaleAI', exact: true }).click();
    await page.getByRole('button', { name: 'Bật hội thoại tự động', exact: true }).click();
    await page.getByText('Đang nghe bạn nói…', { exact: true }).waitFor();
    await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
    await page.getByRole('button', { name: 'Bật hội thoại tự động', exact: true }).waitFor();
    await page.waitForFunction(() => window.__accountQA.stops === 1); await page.waitForTimeout(400);
    assert.deepEqual(await page.evaluate(() => ({ mic: window.__accountQA.mic, stops: window.__accountQA.stops })), { mic: 1, stops: 1 }); checks++;
    const messages = await peer.evaluate(() => window.__authMessages);
    assert.ok(messages.length >= 1); assert.ok(messages.every(keys => keys.join(',') === 'nonce,type')); await peer.close(); checks++;
    step = 'account-isolation'; await accountLink().click(); await login('qa_account_b', 'register');
    assert.equal(await page.locator('#account-balance').inputValue(), '');
    assert.equal(await page.getByRole('button', { name: 'Tìm lại với điều kiện này', exact: true }).count(), 0);
    await page.getByRole('link', { name: 'Sửa số đo, chiều cao và cân nặng', exact: true }).click();
    await page.getByLabel('Ngực (cm)', { exact: true }).waitFor(); assert.equal(await page.getByLabel('Ngực (cm)', { exact: true }).inputValue(), ''); checks++;
    step = 'return-owner'; await accountLink().click(); await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click(); await login('qa_account_a', 'login');
    assert.equal(await page.locator('#account-balance').inputValue(), '1000000');
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false); checks++;
    step = 'keyboard'; await page.locator('#account-balance').focus(); await page.keyboard.press('Tab');
    assert.equal(await page.getByRole('button', { name: 'Lưu số dư', exact: true }).evaluate(e => e === document.activeElement), true); checks++;
    step = 'delete-history'; await page.getByRole('button', { name: 'Xóa lịch sử tìm kiếm', exact: true }).click();
    await page.getByRole('button', { name: 'Xác nhận xóa lịch sử', exact: true }).click();
    await page.getByText('Chưa có lượt tìm kiếm đã lưu.', { exact: true }).waitFor(); checks++;
    step = 'delete-account'; await page.getByRole('button', { name: 'Xóa tài khoản và dữ liệu', exact: true }).click();
    await page.locator('#delete-account-password').fill('synthetic-password-value');
    await page.getByRole('button', { name: 'Xác nhận xóa vĩnh viễn', exact: true }).click(); await page.locator('#account-username').waitFor(); checks++;
    assert.equal(externalCalls, 0); assert.equal(pageErrors, 0);
    assert.deepEqual(await page.evaluate(() => Object.keys(localStorage)), ['anon_id']);
    console.log(JSON.stringify({ checks, externalCalls, pageErrors, storage: 'anon_id only', screenshotsOrRecordings: 0 }));
  } catch (error) { console.error(JSON.stringify({ failedStep: step, error: error.name, checks, externalCalls, pageErrors })); process.exitCode = 1; }
  finally { await browser.close(); }
})().catch(error => { console.error(error.name); process.exitCode = 1; });
