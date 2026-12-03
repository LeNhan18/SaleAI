// Chạy helper thuần bằng TypeScript hiện có, không thêm test runner/dependency.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ts = require("typescript");

const source = fs.readFileSync(path.join(__dirname, "../lib/voiceActivity.ts"), "utf8");
const code = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText;
const moduleValue = { exports: {} };
vm.runInNewContext(code, { module: moduleValue, exports: moduleValue.exports });
const { initialVoiceActivity, advanceVoiceActivity } = moduleValue.exports;

let state = initialVoiceActivity();
for (let time = 0; time < 12000; time += 20) state = advanceVoiceActivity(state, 0.004, time);
assert.equal(state.speechSeen, false);
assert.equal(state.ended, false);

state = initialVoiceActivity();
for (let time = 0; time < 100; time += 20) state = advanceVoiceActivity(state, 0.1, time);
for (let time = 100; time < 1200; time += 20) state = advanceVoiceActivity(state, 0.001, time);
assert.equal(state.speechSeen, false, "Một tiếng động ngắn không thành lượt nói");

state = initialVoiceActivity();
state = advanceVoiceActivity(state, 0.08, 0);
state = advanceVoiceActivity(state, 0.08, 179);
assert.equal(state.speechSeen, false);
state = advanceVoiceActivity(state, 0.08, 180);
assert.equal(state.speechSeen, true);
state = advanceVoiceActivity(state, 0.001, 900);
assert.equal(state.ended, false, "Chưa đủ khoảng lặng");
state = advanceVoiceActivity(state, 0.08, 920);
state = advanceVoiceActivity(state, 0.001, 1669);
assert.equal(state.ended, false);
state = advanceVoiceActivity(state, 0.001, 1670);
assert.equal(state.ended, true);
assert.equal(advanceVoiceActivity(state, 0.3, 1800), state, "Một lượt đã chốt không chốt lần nữa");

state = initialVoiceActivity();
assert.equal(advanceVoiceActivity(state, NaN, 50), state);
assert.equal(advanceVoiceActivity(state, Infinity, 50), state);
assert.equal(advanceVoiceActivity(state, 0.05, NaN), state);
process.stdout.write("Voice activity checks passed: silence, impulse, speech threshold, pause, resume, dedupe, invalid input.\n");
