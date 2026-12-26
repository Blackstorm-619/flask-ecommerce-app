// Every item is shown as a one-off photographic print. With no product photos,
// the "image" is an abstract composition derived from the item's barcode, so
// it is stable across visits and unique per item.

interface Tone {
  light: string;
  mid: string;
  dark: string;
}

// Darkroom print tones: plain silver, warm sepia, cool selenium.
const TONES: readonly Tone[] = [
  { light: "#F7F0E6", mid: "#8C7F78", dark: "#231A1B" },
  { light: "#F6E7CF", mid: "#9A7D5E", dark: "#2B1C14" },
  { light: "#EDEFF0", mid: "#7D8487", dark: "#1C2022" },
];

function hash(text: string): number {
  // FNV-1a, then a final avalanche so similar barcodes spread out.
  let h = 2166136261;
  for (const char of text) {
    h ^= char.charCodeAt(0);
    h = Math.imul(h, 16777619);
  }
  h ^= h >>> 16;
  h = Math.imul(h, 0x85ebca6b);
  h ^= h >>> 13;
  return h >>> 0;
}

/** Deterministic pseudo-random numbers in [0, 1) from a seed. */
function sequence(seed: number): () => number {
  let state = seed || 1;
  return () => {
    state ^= state << 13;
    state ^= state >>> 17;
    state ^= state << 5;
    return (state >>> 0) / 4294967296;
  };
}

const pct = (n: number) => `${Math.round(n * 100)}%`;

type Composer = (t: Tone, rand: () => number) => string;

const COMPOSITIONS: readonly Composer[] = [
  // A bright source in the dark.
  (t, rand) => {
    const r = 0.1 + rand() * 0.1;
    return `radial-gradient(circle at ${pct(0.25 + rand() * 0.5)} ${pct(0.25 + rand() * 0.4)}, ${t.light} 0 ${pct(r)}, ${t.mid} ${pct(r * 2)}, ${t.dark} ${pct(r * 4)})`;
  },
  // Slats of light over a diagonal falloff.
  (t, rand) => {
    const gap = 10 + Math.floor(rand() * 18);
    const angle = Math.floor(rand() * 2) ? 90 : 0;
    return `repeating-linear-gradient(${angle}deg, ${t.light}33 0 2px, transparent 2px ${gap}px), linear-gradient(${140 + Math.floor(rand() * 60)}deg, ${t.mid}, ${t.dark})`;
  },
  // Two dark forms on a pale ground.
  (t, rand) => {
    const r = 0.1 + rand() * 0.06;
    const y = pct(0.4 + rand() * 0.25);
    const left = pct(0.5 - r * 0.9);
    const right = pct(0.5 + r * 0.9);
    return `radial-gradient(circle at ${left} ${y}, ${t.dark} 0 ${pct(r)}, transparent ${pct(r + 0.01)}), radial-gradient(circle at ${right} ${y}, ${t.dark} 0 ${pct(r)}, transparent ${pct(r + 0.01)}), linear-gradient(${t.light}, ${t.mid})`;
  },
  // A horizon with a low sun.
  (t, rand) => {
    const h = 0.5 + rand() * 0.2;
    const r = 0.08 + rand() * 0.08;
    return `radial-gradient(circle at ${pct(0.2 + rand() * 0.6)} ${pct(h)}, ${t.light} 0 ${pct(r)}, transparent ${pct(r + 0.01)}), linear-gradient(180deg, ${t.mid} 0 ${pct(h)}, ${t.dark} ${pct(h)})`;
  },
  // Ripples spreading from one point.
  (t, rand) => {
    const ring = 14 + Math.floor(rand() * 14);
    return `repeating-radial-gradient(circle at ${pct(0.2 + rand() * 0.6)} ${pct(0.2 + rand() * 0.6)}, ${t.mid} 0, ${t.dark} ${ring}px)`;
  },
  // A hard diagonal split with a light edge.
  (t, rand) => {
    const angle = 20 + Math.floor(rand() * 140);
    const at = 0.4 + rand() * 0.2;
    return `linear-gradient(${angle}deg, ${t.dark} 0 ${pct(at)}, ${t.light} ${pct(at)} ${pct(at + 0.015)}, ${t.mid} ${pct(at + 0.015)})`;
  },
  // A dot screen, like an enlarged halftone.
  (t, rand) => {
    const size = 14 + Math.floor(rand() * 12);
    return `radial-gradient(circle, ${t.light} 0 22%, transparent 24%) 0 0 / ${size}px ${size}px, linear-gradient(${Math.floor(rand() * 180)}deg, ${t.mid}, ${t.dark})`;
  },
];

export function printArt(barcode: string): string {
  const rand = sequence(hash(barcode));
  const tone = TONES[Math.floor(rand() * TONES.length)] ?? TONES[0]!;
  const compose = COMPOSITIONS[Math.floor(rand() * COMPOSITIONS.length)] ?? COMPOSITIONS[0]!;
  return compose(tone, rand);
}
