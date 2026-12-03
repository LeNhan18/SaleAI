const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");
const source = fs.readFileSync(path.join(__dirname, "../lib/voiceTurn.ts"), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const moduleValue = { exports: {} };
vm.runInNewContext(code, { module: moduleValue, exports: moduleValue.exports });
const { guardVoiceResult } = moduleValue.exports;

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

(async () => {
  const intent = { category: "ao_so_mi" };
  const snapshot = { version: 1, intent, busy: false, speaking: false };
  for (const update of [
    { intent: { category: "ao_thun" } },
    { busy: true },
    { speaking: true },
    // Request mới có thể bắt đầu và kết thúc trước khi parse cũ trả về,
    // kể cả khi intent vẫn giữ cùng reference và busy đã về false.
    { version: 2 },
  ]) {
    const task = deferred();
    let current = { ...snapshot };
    let submits = 0;
    const guarded = guardVoiceResult(task.promise, snapshot, () => current).then((result) => {
      if (result) submits += 1;
    });
    current = { ...current, ...update };
    task.resolve({ mode: "delta" });
    await guarded;
    assert.equal(submits, 0, "Lượt parse cũ không được ghi đè thao tác mới");
  }

  const task = deferred();
  let current = { ...snapshot };
  const ignoredError = guardVoiceResult(task.promise, snapshot, () => current);
  current = { ...current, version: 3, busy: true };
  task.reject(new Error("old-parse-error"));
  assert.equal(await ignoredError, null);

  const parsed = { mode: "new" };
  const accepted = await guardVoiceResult(Promise.resolve(parsed), snapshot, () => snapshot);
  assert.equal(accepted, parsed, "Lượt hiện hành vẫn dùng đúng một kết quả parse");
  let ownSubmits = 0;
  if (accepted) {
    ownSubmits += 1;
    current = { ...snapshot, version: 4, busy: true };
  }
  assert.equal(ownSubmits, 1, "Busy của chính submit không gây gọi lại hoặc tự hủy");
  process.stdout.write("Voice turn checks passed: stale context, busy, speaking, request generation, stale error, current result.\n");
})().catch((error) => { process.stderr.write(error.message + "\n"); process.exitCode = 1; });
