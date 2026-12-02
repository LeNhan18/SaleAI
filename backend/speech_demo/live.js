"use strict";

liveButton.addEventListener("click", async () => {
  if (liveActive) {
    stopLive?.();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) {
    status.textContent = "Trình duyệt chưa hỗ trợ micro trực tiếp. Bạn có thể ghi âm hoặc chọn tệp.";
    return;
  }
  liveActive = true;
  updateControls();
  status.textContent = "Đang mở micro và nạp Zipformer…";
  let context, microphone, processor, session, timer, flushTimer;
  let offset = 0;
  const controller = new AbortController();
  const stopTracks = () => microphone?.getTracks().forEach(track => track.stop());
  const headers = () => ({
    "Content-Type": "application/octet-stream",
    "X-Speech-Session": session || "",
    "X-Sample-Offset": String(offset),
  });
  async function post(action, body) {
    const response = await fetch("/live/" + action, {
      method: "POST", headers: headers(), body, signal: controller.signal,
    });
    if (!response.ok) throw new Error((await response.json()).error);
    return response;
  }
  function cancelSession() {
    if (!session) return;
    void fetch("/live/cancel", { method: "POST", headers: headers(), keepalive: true }).catch(() => {});
    session = null;
  }
  function onLeave() {
    stopTracks();
    controller.abort();
    cancelSession();
  }
  window.addEventListener("pagehide", onLeave);
  try {
    context = new AudioContext({ sampleRate: rate });
    await context.resume();
    await context.audioWorklet.addModule("/microphone.js");
    microphone = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
    const source = context.createMediaStreamSource(microphone);
    processor = new AudioWorkletNode(context, "saleai-microphone", { channelCount: 1, channelCountMode: "explicit" });
    const started = await post("start");
    session = (await started.json()).session;
    resetResults();
    show({ kind: "start", model: "zipformer" });
    $("#whisper .transcript").textContent = "Chờ bạn dừng micro.";
    status.textContent = "Đang nghe trực tiếp. Micro tự dừng sau 30 giây.";
    liveButton.textContent = "Dừng và đối chiếu";
    const packets = new ReadableStream({
      start(queue) {
        processor.port.onmessage = ({ data }) => {
          if (data !== null) {
            queue.enqueue(data);
            return;
          }
          clearTimeout(timer);
          clearTimeout(flushTimer);
          stopLive = null;
          stopTracks();
          updateControls();
          status.textContent = "Đã dừng micro. Đang chốt bản chép và chạy Whisper…";
          queue.close();
        };
        processor.onprocessorerror = () => queue.error(new Error("Micro bị gián đoạn. Hãy ghi lại."));
        stopLive = () => {
          stopLive = null;
          updateControls();
          stopTracks();
          processor.port.postMessage("finish");
          flushTimer = setTimeout(() => queue.error(new Error("Không nhận được đoạn cuối từ micro.")), 2000);
        };
      },
    });
    microphone.getAudioTracks()[0].addEventListener("ended", () => stopLive?.(), { once: true });
    timer = setTimeout(() => stopLive?.(), 30000);
    // The processor writes silence to its output, so this never plays the microphone back.
    processor.connect(context.destination);
    source.connect(processor);
    updateControls();
    const chunks = [];
    const reader = packets.getReader();
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      const partial = await (await post("chunk", value)).json();
      offset += value.length;
      chunks.push(value);
      if (partial.text) show({ kind: "partial", model: "zipformer", ...partial });
    }
    if (!offset) throw new Error("Micro chưa thu được âm thanh. Hãy thử ghi lại.");
    preview(wavFromPcm(chunks, offset));
    await readResults(await post("finish"));
    session = null;
  } catch (error) {
    status.textContent = error.name === "NotAllowedError" || error.name === "NotFoundError"
      ? "Không mở được micro. Kiểm tra quyền micro hoặc chọn tệp âm thanh."
      : (error.message || "Nhận diện trực tiếp bị gián đoạn. Hãy thử lại.");
  } finally {
    stopLive = null;
    clearTimeout(timer);
    clearTimeout(flushTimer);
    stopTracks();
    if (processor) {
      processor.port.close();
      processor.disconnect();
    }
    if (context) await context.close();
    cancelSession();
    window.removeEventListener("pagehide", onLeave);
    liveButton.textContent = "Nhận diện trực tiếp";
    liveActive = false;
    updateControls();
  }
});
