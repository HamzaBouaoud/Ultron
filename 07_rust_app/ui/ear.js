// Runs on the browser's sound thread: packs the microphone into 100 ms pieces.
class Ear extends AudioWorkletProcessor {
  constructor() { super(); this.piece = new Int16Array(1600); this.filled = 0; }
  process([input]) {
    for (const sample of input[0] ?? []) {
      this.piece[this.filled++] = Math.max(-1, Math.min(1, sample)) * 32767;
      if (this.filled === 1600) {
        this.port.postMessage(this.piece.buffer, [this.piece.buffer]);
        this.piece = new Int16Array(1600);
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("ear", Ear);
