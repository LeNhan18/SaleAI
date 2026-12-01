"use strict";

const $ = selector => document.querySelector(selector);
const record = $("#record");
const liveButton = $("#live");
const file = $("#file");
const compare = $("#compare");
const status = $("#status");
const player = $("#audio");
const rate = 16000;
let input, previewUrl, recorder, recordingTimer;
let recording = false;
let busy = false;
let liveActive = false;
let stopLive;
const sampleLabels = ["Mẫu: Áo phỏng vấn", "Mẫu: Quần jean navy"];

function updateControls() {
  record.disabled = busy || liveActive;
  liveButton.disabled = busy || recording || (liveActive && !stopLive);
  file.disabled = busy || recording || liveActive;
  file.parentElement.classList.toggle("disabled", file.disabled);
  compare.disabled = file.disabled || !input;
  $("#paced").disabled = file.disabled;
  for (const button of $("#samples").querySelectorAll("button")) button.disabled = file.disabled;
}

function wavFromSamples(samples) {
  const pcm = Int16Array.from(samples, sample =>
    Math.max(-32768, Math.min(32767, Math.round(sample * 32768))));
  return wavFromPcm([pcm], samples.length);
}

function wavFromPcm(chunks, length) {
  const bytes = new ArrayBuffer(44);
  const view = new DataView(bytes);
  const ascii = (offset, text) => {
    for (const [index, char] of [...text].entries()) view.setUint8(offset + index, char.charCodeAt(0));
  };
  ascii(0, "RIFF");
  view.setUint32(4, 36 + length * 2, true);
  ascii(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, "data");
  view.setUint32(40, length * 2, true);
  return new Blob([bytes, ...chunks], { type: "audio/wav" });
}

function preview(blob) {
  input = blob;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(input);
  player.src = previewUrl;
  player.hidden = false;
}

async function prepareAudio(blob, label, trimRecording = false) {
  if (blob.size > 16 * 1024 * 1024) throw new Error("Chọn tệp âm thanh nhỏ hơn 16 MB.");
  const decoder = new AudioContext();
  let decoded;
  try {
    decoded = await decoder.decodeAudioData(await blob.arrayBuffer());
  } catch {
    throw new Error("Trình duyệt không đọc được tệp này. Thử WAV hoặc MP3.");
  } finally {
    await decoder.close();
  }
  if (decoded.duration <= 0 || (!trimRecording && decoded.duration > 30)) {
    throw new Error("Chọn đoạn âm thanh dài tối đa 30 giây.");
  }
  const length = Math.max(1, Math.floor(Math.min(decoded.duration, 30) * rate));
  const offline = new OfflineAudioContext(1, length, rate);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const audio = await offline.startRendering();
  preview(wavFromSamples(audio.getChannelData(0)));
  resetResults();
  status.textContent = label + " đã sẵn sàng.";
}

async function loadAudio(load, label, trimRecording = false) {
  busy = true;
  updateControls();
  status.textContent = "Đang chuẩn bị âm thanh…";
  try {
    await prepareAudio(await load(), label, trimRecording);
  } catch (error) {
    status.textContent = error.message + (input ? " Có thể chạy lại đoạn âm thanh trước." : "");
  } finally {
    busy = false;
    updateControls();
  }
}

file.addEventListener("change", () => {
  const selected = file.files[0];
  if (selected) void loadAudio(() => selected, "Tệp âm thanh");
  file.value = "";
});

record.addEventListener("click", async () => {
  if (recording) {
    if (recorder.state === "recording") recorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
    status.textContent = "Trình duyệt này chưa hỗ trợ ghi âm. Bạn có thể chọn tệp âm thanh.";
    return;
  }
  busy = true;
  updateControls();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    recorder = new MediaRecorder(stream);
    let recordingError = false;
    recorder.addEventListener("dataavailable", event => chunks.push(event.data));
    recorder.addEventListener("error", () => { recordingError = true; });
    recorder.addEventListener("stop", () => {
      clearTimeout(recordingTimer);
      stream.getTracks().forEach(track => track.stop());
      recording = false;
      $("#record-label").textContent = "Bắt đầu ghi âm";
      if (recordingError) {
        status.textContent = "Ghi âm bị gián đoạn. Bạn có thể thử lại.";
        updateControls();
      } else {
        void loadAudio(() => new Blob(chunks, { type: recorder.mimeType }), "Bản ghi", true);
      }
    }, { once: true });
    recorder.start();
    recording = true;
    $("#record-label").textContent = "Dừng ghi âm";
    status.textContent = "Đang ghi âm. Bản ghi tự dừng sau 30 giây.";
    recordingTimer = setTimeout(() => {
      if (recorder.state === "recording") recorder.stop();
    }, 30000);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    status.textContent = "Không mở được micro. Kiểm tra quyền micro hoặc chọn tệp âm thanh.";
  } finally {
    busy = false;
    updateControls();
  }
});

function resetResults() {
  for (const name of ["zipformer", "whisper"]) {
    const card = $("#" + name);
    card.querySelector(".transcript").textContent = "Chưa có bản chép.";
    for (const metric of card.querySelectorAll("dd")) metric.textContent = "—";
  }
}

const ms = new Intl.NumberFormat("vi-VN");
function show(event) {
  const card = document.getElementById(event.model);
  const transcript = card.querySelector(".transcript");
  if (event.kind === "start") {
    transcript.textContent = "Đang chạy model…";
  } else if (event.kind === "partial" || event.kind === "result" || event.kind === "error") {
    transcript.textContent = event.text || "Không nhận ra lời nói.";
  }
  if (event.kind === "result") {
    card.querySelector(".first").textContent = event.first_seconds === null
      ? "—" : ms.format(event.first_seconds) + " s";
    card.querySelector(".compute").textContent = ms.format(event.compute_ms) + " ms";
    card.querySelector(".final").textContent = ms.format(event.final_ms) + " ms";
  }
}

async function readResults(response) {
  if (!response.ok) throw new Error((await response.json()).error);
  const completed = new Set();
  let failed = false;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop();
    for (const line of lines) {
      if (!line) continue;
      const event = JSON.parse(line);
      show(event);
      if (event.kind === "result" || event.kind === "error") completed.add(event.model);
      if (event.kind === "error") failed = true;
    }
  }
  if (completed.size !== 2) throw new Error("Kết nối bị gián đoạn trước khi nhận đủ hai kết quả.");
  status.textContent = failed ? "Có model không chạy được. Xem thông báo bên dưới."
    : "Hoàn tất. Bạn có thể nghe lại và đối chiếu hai bản chép.";
}

compare.addEventListener("click", async () => {
  busy = true;
  updateControls();
  resetResults();
  status.textContent = "Đang nhận diện. Lượt đầu cần thêm thời gian để nạp model.";
  try {
    const url = $("#paced").checked ? "/compare" : "/compare/fast";
    await readResults(await fetch(url, { method: "POST", body: input }));
  } catch (error) {
    status.textContent = error.message || "Không kết nối được máy chủ demo.";
  } finally {
    busy = false;
    updateControls();
  }
});

fetch("/samples").then(response => response.json()).then(names => {
  for (const name of names) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name === "gtts-vi-0.wav" ? sampleLabels[0] : sampleLabels[1];
    button.addEventListener("click", () => void loadAudio(async () => {
      const response = await fetch("/samples/" + name);
      if (!response.ok) throw new Error("Không mở được âm thanh mẫu.");
      return response.blob();
    }, button.textContent));
    $("#samples").append(button);
  }
  updateControls();
}).catch(() => {});
