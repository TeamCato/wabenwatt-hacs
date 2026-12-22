// Power colours of the live map on wabenwatt.de (mapColors.ts there): green to
// orange over log10 of the power, a neutral for 0 W.

export type RGB = readonly [number, number, number];

const RAMP: readonly RGB[] = [
  [200, 230, 201], // 100 W
  [174, 213, 129], // 1 kW
  [220, 231, 117], // 10 kW
  [255, 213, 79], // 100 kW
  [251, 140, 0], // 1 MW
];
const NEUTRAL = { light: [225, 226, 222], dark: [86, 83, 76] } as const;

export function colorForPower(watts: number | null, dark: boolean): RGB {
  const anchors = [NEUTRAL[dark ? 'dark' : 'light'], ...RAMP];
  const t = watts === null || watts <= 0 ? 0 : watts <= 100 ? watts / 100 : Math.log10(watts) - 1;
  const i = Math.min(anchors.length - 2, Math.floor(t));
  const f = Math.min(1, t - i);
  const [a, b] = [anchors[i]!, anchors[i + 1]!];
  const mix = (c: 0 | 1 | 2) => Math.round(a[c] + (b[c] - a[c]) * f);
  return [mix(0), mix(1), mix(2)];
}

/** Lighter (amount > 0) or darker (amount < 0) variant, as a CSS colour. */
export function shade([r, g, b]: RGB, amount: number): string {
  const mix = (c: number) => Math.round(amount >= 0 ? c + (255 - c) * amount : c * (1 + amount));
  return `rgb(${mix(r)} ${mix(g)} ${mix(b)})`;
}

export function inkOn([r, g, b]: RGB): string {
  return 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#111827' : '#ffffff';
}
