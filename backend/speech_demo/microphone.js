"use strict";

class MicrophoneProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.chunk = new Int16Array(1600);
    this.used = 0;
    this.total = 0;
    this.done = false;
    this.port.onmessage = () => this.finish();
  }

  flush() {
    if (!this.used) return;
    const packet = this.chunk.slice(0, this.used);
    this.port.postMessage(packet, [packet.buffer]);
    this.used = 0;
  }

  finish() {
    if (this.done) return;
    this.done = true;
    this.flush();
    this.port.postMessage(null);
  }

  process(inputs) {
    const mono = inputs[0][0];
    if (!this.done && mono) {
      for (const sample of mono) {
        this.chunk[this.used++] = Math.max(-32768, Math.min(32767, Math.round(sample * 32768)));
        this.total++;
        if (this.used === this.chunk.length) this.flush();
        if (this.total === 30 * sampleRate) {
          this.finish();
          break;
        }
      }
    }
    return !this.done;
  }
}

registerProcessor("saleai-microphone", MicrophoneProcessor);
