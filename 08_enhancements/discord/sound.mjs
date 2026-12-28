/** Changes sound between Discord's form (48,000 per second, stereo) and Ultron's.
 *  Ultron listens at 16,000 per second and speaks at 44,100, both mono. All samples are 16-bit. */

const TAPS = 48;
// A low-pass filter. Without it, high sounds would turn into wrong low ones at 16,000.
const FILTER = Float64Array.from({ length: TAPS }, (_, i) => {
  const x = i - (TAPS - 1) / 2, cut = 7200 / 48000;
  return 2 * cut * (Math.sin(2 * Math.PI * cut * x) / (2 * Math.PI * cut * x)) * (0.54 - 0.46 * Math.cos((2 * Math.PI * i) / (TAPS - 1)));
});

const clip = (x) => Math.max(-32768, Math.min(32767, Math.round(x)));

/** What the person says, for Whisper. Keeps the end of each piece, so pieces join without clicks. */
export class ToListener {
  before = new Float64Array(TAPS);

  convert(bytes) {
    const count = Math.floor(bytes.length / 4);
    const all = new Float64Array(TAPS + count);
    all.set(this.before);
    for (let i = 0; i < count; i++) all[TAPS + i] = (bytes.readInt16LE(i * 4) + bytes.readInt16LE(i * 4 + 2)) / 2;
    const out = Buffer.alloc(Math.floor(count / 3) * 2);        // Discord's 20 ms pieces divide by 3 exactly
    for (let i = 0; i < out.length / 2; i++) {
      let sum = 0;
      for (let t = 0; t < TAPS; t++) sum += all[i * 3 + 3 + t] * FILTER[t];
      out.writeInt16LE(clip(sum), i * 2);
    }
    this.before = all.slice(-TAPS);
    return out;
  }
}

/** Ultron's voice, for Discord. Works while the voice is still being made. */
export async function* toDiscord(pieces) {
  const step = 44100 / 48000;
  let odd = Buffer.alloc(0), wave = [0, 0], at = 1;             // two older samples, for the curve
  for await (const piece of pieces) {
    const bytes = Buffer.concat([odd, piece]);
    const count = bytes.length >> 1;
    odd = bytes.subarray(count * 2);
    for (let i = 0; i < count; i++) wave.push(bytes.readInt16LE(i * 2));
    const out = [];
    while (at + 2 < wave.length) {
      const i = Math.floor(at), f = at - i, [a, b, c, d] = [wave[i - 1], wave[i], wave[i + 1], wave[i + 2]];
      out.push(clip(b + 0.5 * f * (c - a + f * (2 * a - 5 * b + 4 * c - d + f * (3 * (b - c) + d - a)))));
      at += step;
    }
    const used = Math.floor(at) - 1;
    wave = wave.slice(used);
    at -= used;
    if (!out.length) continue;
    const both = Buffer.alloc(out.length * 4);
    out.forEach((x, i) => { both.writeInt16LE(x, i * 4); both.writeInt16LE(x, i * 4 + 2); });
    yield both;
  }
}
