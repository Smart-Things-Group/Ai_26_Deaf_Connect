// Gom mẫu micro thành khối 32 ms rồi chuyển cho mic.js.
registerProcessor("dcv-mic", class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(Math.round(sampleRate * 0.032));
    this.filled = 0;
  }
  process(inputs) {
    const input = inputs[0][0];
    if (!input) return true;
    for (let i = 0; i < input.length; i++) {
      this.block[this.filled++] = input[i];
      if (this.filled === this.block.length) { this.port.postMessage(this.block); this.filled = 0; }
    }
    return true;
  }
});
